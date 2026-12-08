"""Step 3: the backfill and the constraints that follow it.

The backfill reads the legacy text column, so its tests run against a database migrated
only as far as step 3 (`conn_before_drop`), which is the schema that migration ran on.
"""

import csv
import importlib.util

import psycopg
import pytest
from test_commitment import OTHER_INPUTS, SHAPES_IN_THE_CSV

from api.commitment import parse_commitment
from api.config import CSV_PATH, MIGRATIONS_DIR


def load_backfill():
    path = MIGRATIONS_DIR / "0003_backfill_commitment_cents_and_currency.py"
    spec = importlib.util.spec_from_file_location("backfill", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


backfill = load_backfill()


def csv_commitments():
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        return sorted({row["commitment"] for row in csv.DictReader(f)})


def structured(conn, fund_id):
    return conn.execute(
        "SELECT commitment_cents, currency FROM funds WHERE fund_id = %s", (fund_id,)
    ).fetchone()


def test_sql_and_python_parsers_agree(conn):
    """The migration's frozen SQL rules and api/commitment.py give identical answers for
    every distinct value in the CSV and for every edge case in the parser's own tests."""
    conn.execute(backfill.PARSE_FUNCTION_SQL)
    inputs = csv_commitments() + [text for text, _ in SHAPES_IN_THE_CSV + OTHER_INPUTS]
    assert len(inputs) > 100
    for text in inputs:
        from_sql = conn.execute(
            "SELECT cents, currency FROM pg_temp.parse_commitment(%s)", (text,)
        ).fetchone()
        assert from_sql == (parse_commitment(text) or (None, None)), repr(text)


def test_every_seeded_row_is_backfilled_from_its_text(conn_before_drop):
    rows = conn_before_drop.execute("SELECT commitment, commitment_cents, currency FROM funds").fetchall()
    assert len(rows) == 500
    for text, cents, currency in rows:
        assert (cents, currency) == (parse_commitment(text) or (None, None)), repr(text)
    assert sum(cents is not None for _, cents, _ in rows) == 475


def test_backfill_reconciles_rows_left_stale_by_the_step_2_rollout(conn_before_drop):
    """During the step 2 rollout an older instance writes only the text. The three ways
    that leaves a row wrong, and the backfill correcting each from the text:"""
    conn = conn_before_drop
    set_row = "UPDATE funds SET commitment = %s, commitment_cents = %s, currency = %s WHERE fund_id = %s"
    conn.execute(set_row, (None, 200_000_000, "EUR", "F-1004"))  # text cleared, cents left behind
    conn.execute(set_row, ("£9 GBP", 200_000_000, "EUR", "F-1005"))  # text changed, cents left behind
    conn.execute(set_row, ("$5 USD", None, None, "F-1007"))  # written by old code, never filled

    assert backfill.up(conn) == 3
    assert structured(conn, "F-1004") == (None, None)
    assert structured(conn, "F-1005") == (900, "GBP")
    assert structured(conn, "F-1007") == (500, "USD")

    assert backfill.up(conn) == 0  # idempotent: a second pass finds nothing to change


@pytest.mark.parametrize(
    "cents, currency",
    [
        (100, None),  # amount without currency
        (None, "USD"),  # currency without amount
        (-1, "USD"),
        (100, "usd"),
        (100, "US"),
    ],
)
def test_constraints_reject_malformed_values(conn, cents, currency):
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "UPDATE funds SET commitment_cents = %s, currency = %s WHERE fund_id = 'F-1004'",
            (cents, currency),
        )


def test_constraints_are_validated(conn):
    unvalidated = conn.execute(
        "SELECT conname FROM pg_constraint WHERE conrelid = 'funds'::regclass AND NOT convalidated"
    ).fetchall()
    assert unvalidated == []
