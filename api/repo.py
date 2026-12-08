"""Every SQL statement the API runs lives here.

Columns are always named explicitly (no SELECT *, no positional INSERT), so adding a
column to the table never changes what this version of the code reads or writes.

Step 4 (read new): reads come from commitment_cents and currency, which are now the
source of truth. Writes still fill the legacy `commitment` text as well, because
instances on the previous step are still reading it during the rollout.
"""

from psycopg import Connection

COLUMNS = (
    "fund_id, fund_name, manager, strategy, vintage_year, commitment_cents, currency, reported_at"
)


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
    return conn.execute(
        f"""
        INSERT INTO funds (fund_id, fund_name, manager, strategy, vintage_year,
                           commitment, commitment_cents, currency, reported_at)
        VALUES (%(fund_id)s, %(fund_name)s, %(manager)s, %(strategy)s, %(vintage_year)s,
                %(commitment)s, %(commitment_cents)s, %(currency)s, %(reported_at)s)
        ON CONFLICT (fund_id) DO NOTHING
        RETURNING {COLUMNS}
        """,
        fund,
    ).fetchone()


def update_commitment(
    conn: Connection,
    fund_id: str,
    commitment: str | None,
    commitment_cents: int | None,
    currency: str | None,
) -> dict | None:
    return conn.execute(
        f"""
        UPDATE funds
        SET commitment = %s, commitment_cents = %s, currency = %s
        WHERE fund_id = %s
        RETURNING {COLUMNS}
        """,
        (commitment, commitment_cents, currency, fund_id),
    ).fetchone()
