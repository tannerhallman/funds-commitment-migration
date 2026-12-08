"""Every SQL statement the API runs lives here.

Columns are always named explicitly (no SELECT *, no positional INSERT), so adding a
column to the table never changes what this version of the code reads or writes.

Step 2 (dual-write): reads still come from the `commitment` text column, which remains
the source of truth. Every write now also fills commitment_cents and currency, derived
from that text in the same statement, so the two representations cannot disagree on a
row written by this version.
"""

from psycopg import Connection

from .commitment import parse_commitment

COLUMNS = "fund_id, fund_name, manager, strategy, vintage_year, commitment, reported_at"


def list_funds(conn: Connection, q: str | None, strategy: str | None) -> list[dict]:
    where, params = [], {}
    if q:
        where.append("(fund_name ILIKE %(q)s OR manager ILIKE %(q)s OR fund_id ILIKE %(q)s)")
        params["q"] = f"%{q}%"
    if strategy:
        where.append("strategy = %(strategy)s")
        params["strategy"] = strategy
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    return conn.execute(
        f"SELECT {COLUMNS} FROM funds {clause} ORDER BY fund_id", params
    ).fetchall()


def get_fund(conn: Connection, fund_id: str) -> dict | None:
    return conn.execute(
        f"SELECT {COLUMNS} FROM funds WHERE fund_id = %s", (fund_id,)
    ).fetchone()


def create_fund(conn: Connection, fund: dict) -> dict | None:
    """Returns None if the fund_id already exists."""
    cents, currency = _structured(fund["commitment"])
    return conn.execute(
        f"""
        INSERT INTO funds (fund_id, fund_name, manager, strategy, vintage_year,
                           commitment, commitment_cents, currency, reported_at)
        VALUES (%(fund_id)s, %(fund_name)s, %(manager)s, %(strategy)s, %(vintage_year)s,
                %(commitment)s, %(commitment_cents)s, %(currency)s, %(reported_at)s)
        ON CONFLICT (fund_id) DO NOTHING
        RETURNING {COLUMNS}
        """,
        {**fund, "commitment_cents": cents, "currency": currency},
    ).fetchone()


def update_commitment(conn: Connection, fund_id: str, commitment: str | None) -> dict | None:
    cents, currency = _structured(commitment)
    return conn.execute(
        f"""
        UPDATE funds
        SET commitment = %s, commitment_cents = %s, currency = %s
        WHERE fund_id = %s
        RETURNING {COLUMNS}
        """,
        (commitment, cents, currency, fund_id),
    ).fetchone()


def _structured(commitment: str | None) -> tuple[int | None, str | None]:
    """The new columns for a given text. Unparseable text is still accepted, exactly as
    before this step; it just leaves both new columns NULL (unknown)."""
    return parse_commitment(commitment) or (None, None)
