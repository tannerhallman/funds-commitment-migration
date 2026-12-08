"""Step 5: the API's SQL no longer touches the legacy `commitment` text column."""

from datetime import date

from api import repo

NEW_FUND = {
    "fund_id": "T-1",
    "fund_name": "Test Fund",
    "manager": "Test Manager",
    "strategy": "Buyout",
    "vintage_year": 2024,
    "commitment_cents": 123_456_789,
    "currency": "USD",
    "reported_at": date(2026, 1, 1),
}


def legacy_text(conn, fund_id):
    return conn.execute("SELECT commitment FROM funds WHERE fund_id = %s", (fund_id,)).fetchone()[0]


def has_legacy_column(conn):
    return conn.execute(
        "SELECT 1 FROM information_schema.columns"
        " WHERE table_name = 'funds' AND column_name = 'commitment'"
    ).fetchone() is not None


def test_every_query_works_without_the_legacy_column(conn):
    """The proof that the next step can drop the column under this code: drop it here
    (rolled back with the test) and run every statement the API has."""
    conn.execute("ALTER TABLE funds DROP COLUMN IF EXISTS commitment")

    assert len(repo.list_funds(conn, None, None)) == 500
    assert len(repo.list_funds(conn, "vesper", "Buyout")) > 0
    assert repo.get_fund(conn, "F-1004")[5:7] == (1_500_000_000, "USD")
    assert repo.create_fund(conn, NEW_FUND)[5:7] == (123_456_789, "USD")
    assert repo.create_fund(conn, NEW_FUND) is None  # duplicate id
    assert repo.update_commitment(conn, "T-1", 200_000_000, "EUR")[5:7] == (200_000_000, "EUR")
    assert repo.update_commitment(conn, "T-1", None, None)[5:7] == (None, None)
    assert repo.update_commitment(conn, "NOPE", 1, "USD") is None


def test_writes_leave_the_legacy_text_alone(conn):
    """While the column still exists, this code neither fills nor clears it. The text goes
    stale from here on, which is why step 5 is the last point at which step 3's code
    (which reads the text) could be rolled back to."""
    if not has_legacy_column(conn):
        return  # already dropped by a later step's migration
    repo.update_commitment(conn, "F-1004", 200_000_000, "EUR")
    assert legacy_text(conn, "F-1004") == "$15,000,000 USD"
    repo.create_fund(conn, NEW_FUND)
    assert legacy_text(conn, "T-1") is None
