import csv

import psycopg

from api.config import CSV_PATH


def csv_rows():
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def test_seed_loads_every_fund_with_commitment_verbatim(seeded):
    """Part 1: commitment is loaded as text, untouched (blank fields become NULL)."""
    with psycopg.connect(seeded) as conn:
        loaded = dict(conn.execute("SELECT fund_id, commitment FROM funds").fetchall())
    expected = {r["fund_id"]: (r["commitment"] or None) for r in csv_rows()}
    assert len(expected) == 500
    assert loaded == expected
    assert loaded["F-1168"] == "  $1,250,000 USD  "  # not trimmed, not normalised


def test_migrations_are_recorded_and_rerunning_is_a_noop(migrated):
    from api.migrate import MIGRATIONS_DIR, migrate

    assert migrate(migrated) == []
    with psycopg.connect(migrated) as conn:
        applied = [r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY 1")]
    on_disk = sorted(p.stem for p in MIGRATIONS_DIR.iterdir() if p.name[:4].isdigit())
    assert applied == on_disk
