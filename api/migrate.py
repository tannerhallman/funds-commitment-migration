"""Tiny forward-only migration runner.

Migrations live in migrations/ and are applied in filename order. Which ones exist is
decided by the checkout, so `make migrate` means "bring the database up to this branch".

  NNNN_name.sql  runs inside one transaction together with its bookkeeping row.
  NNNN_name.py   exposes up(conn) and receives an autocommit connection, so it can
                 commit in batches (used for backfills that must not hold one long
                 transaction). It must be idempotent, since a crash can leave it
                 half done and unrecorded.

A session advisory lock serialises runners, so several instances starting at once
during a rolling deploy cannot apply the same migration twice.
"""

import importlib.util
import sys

import psycopg

from .config import DATABASE_URL, MIGRATIONS_DIR

LOCK_KEY = 4_815_162_342


def _files():
    return sorted(
        p
        for p in MIGRATIONS_DIR.iterdir()
        if p.suffix in (".sql", ".py") and p.name[:4].isdigit()
    )


def _run_python(path, conn):
    spec = importlib.util.spec_from_file_location(f"migration_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.up(conn)


def migrate(database_url: str = DATABASE_URL, upto: str | None = None) -> list[str]:
    """Apply pending migrations; if `upto` is given, stop after that version."""
    applied_now = []
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version    text PRIMARY KEY,
                    applied_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )
            done = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
            for path in _files():
                version = path.stem
                if version not in done:
                    record = "INSERT INTO schema_migrations (version) VALUES (%s)"
                    if path.suffix == ".sql":
                        with conn.transaction():
                            conn.execute(path.read_text())
                            conn.execute(record, (version,))
                    else:
                        _run_python(path, conn)
                        conn.execute(record, (version,))
                    applied_now.append(version)
                    print(f"applied  {version}")
                if upto is not None and version == upto:
                    break
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    return applied_now


if __name__ == "__main__":
    if not migrate():
        print("nothing to apply; database is up to date with this checkout")
    sys.exit(0)
