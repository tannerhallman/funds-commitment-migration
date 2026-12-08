"""Steps 2-4: every write keeps the legacy text and the structured columns in step.
From step 4, reads come from the structured columns."""

from datetime import date

from api import repo

NEW_FUND = {
    "fund_id": "T-1",
    "fund_name": "Test Fund",
    "manager": "Test Manager",
    "strategy": "Buyout",
    "vintage_year": 2024,
    "commitment": "$1,234,567.89 USD",
    "commitment_cents": 123_456_789,
    "currency": "USD",
    "reported_at": date(2026, 1, 1),
}


def stored(conn, fund_id):
    return conn.execute(
        "SELECT commitment, commitment_cents, currency FROM funds WHERE fund_id = %s", (fund_id,)
    ).fetchone()


def test_create_writes_text_and_structured_columns(conn):
    repo.create_fund(conn, NEW_FUND)
    assert stored(conn, "T-1") == ("$1,234,567.89 USD", 123_456_789, "USD")


def test_update_rewrites_all_three_columns(conn):
    repo.update_commitment(conn, "F-1004", "€2,000,000 EUR", 200_000_000, "EUR")
    assert stored(conn, "F-1004") == ("€2,000,000 EUR", 200_000_000, "EUR")
    repo.update_commitment(conn, "F-1004", None, None, None)
    assert stored(conn, "F-1004") == (None, None, None)


def test_reads_come_from_the_structured_columns_not_the_text(conn):
    """If the two ever disagreed, the structured columns win: the text is no longer read."""
    conn.execute("UPDATE funds SET commitment = 'stale text' WHERE fund_id = 'F-1004'")
    fund = repo.get_fund(conn, "F-1004")
    assert fund == (
        "F-1004",
        "Longleaf Growth Equity Fund III",
        "Longleaf Holdings",
        "Growth Equity",
        2017,
        1_500_000_000,
        "USD",
        date(2025, 11, 3),
    )
