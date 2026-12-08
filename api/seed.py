"""Drop and recreate the database, then load data/funds.csv.

Seeding always produces the *baseline* state (migration 0001 only, commitment as raw
text) regardless of which branch is checked out. Later migrations are applied by
`make migrate`, which is what lets any step be replayed from the same starting data.
"""

import csv

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from .config import CSV_PATH, DATABASE_URL
from .migrate import migrate

BASELINE = "0001_create_funds"
COLUMNS = (
    "fund_id",
    "fund_name",
    "manager",
    "strategy",
    "vintage_year",
    "commitment",
    "reported_at",
)


def recreate_database(database_url: str) -> None:
    dbname = conninfo_to_dict(database_url)["dbname"]
    admin_url = make_conninfo(database_url, dbname="postgres")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(dbname))
        )
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(dbname)))


def load_csv(database_url: str) -> int:
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    with psycopg.connect(database_url) as conn, conn.cursor() as cur:
        copy_sql = sql.SQL("COPY funds ({}) FROM STDIN").format(
            sql.SQL(", ").join(map(sql.Identifier, COLUMNS))
        )
        with cur.copy(copy_sql) as copy:
            for row in rows:
                # commitment is loaded verbatim as text (odd spacing, "~", "TBD" and all).
                # An empty CSV field becomes NULL, matching Postgres COPY CSV semantics.
                copy.write_row(
                    [row[c] if (c != "commitment" or row[c] != "") else None for c in COLUMNS]
                )
    return len(rows)


if __name__ == "__main__":
    recreate_database(DATABASE_URL)
    migrate(DATABASE_URL, upto=BASELINE)
    print(f"loaded   {load_csv(DATABASE_URL)} funds from {CSV_PATH.name}")
