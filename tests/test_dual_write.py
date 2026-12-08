"""Step 2: every write keeps commitment_cents/currency in step with the commitment text."""

from datetime import date

import pytest

from api import repo

NEW_FUND = {
    "fund_id": "T-1",
    "fund_name": "Test Fund",
    "manager": "Test Manager",
    "strategy": "Buyout",
    "vintage_year": 2024,
    "commitment": "$1,234,567.89 USD",
    "reported_at": date(2026, 1, 1),
}


def stored(conn, fund_id):
    return conn.execute(
        "SELECT commitment, commitment_cents, currency FROM funds WHERE fund_id = %s", (fund_id,)
    ).fetchone()


def test_create_writes_text_and_structured_columns(conn):
    repo.create_fund(conn, NEW_FUND)
    assert stored(conn, "T-1") == ("$1,234,567.89 USD", 123_456_789, "USD")


@pytest.mark.parametrize(
    "text, cents, currency",
    [
        ("€2,000,000 EUR", 200_000_000, "EUR"),
        ("~$5,000,000 USD", 500_000_000, "USD"),
        ("Undisclosed", None, None),  # unknown: text kept, structured columns cleared
        ("not a number", None, None),  # still accepted, as it was before this step
        (None, None, None),
    ],
)
def test_update_rewrites_all_three_columns(conn, text, cents, currency):
    repo.update_commitment(conn, "F-1004", "$1 USD")
    repo.update_commitment(conn, "F-1004", text)
    assert stored(conn, "F-1004") == (text, cents, currency)


def test_reads_still_come_from_the_text_column(conn):
    """The new columns are not trusted yet: most rows have not been backfilled."""
    fund = repo.update_commitment(conn, "F-1004", "USD 10,000,000")
    assert fund[5] == "USD 10,000,000"
    assert len(fund) == 7  # the response shape is unchanged
