"""The API's SQL does not touch the legacy `commitment` text column (dropped in step 6)."""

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


def test_every_query_works_without_the_legacy_column(conn):
    """Every statement the API has, against the final schema. In step 5 this test dropped
    the column itself to prove the drop was safe; from step 6 the migration has done it."""
    columns = [r[0] for r in conn.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'funds'"
    )]
    assert "commitment" not in columns
    assert {"commitment_cents", "currency"} <= set(columns)

    assert len(repo.list_funds(conn, None, None)) == 500
    assert len(repo.list_funds(conn, "vesper", "Buyout")) > 0
    assert repo.get_fund(conn, "F-1004")[5:7] == (1_500_000_000, "USD")
    assert repo.create_fund(conn, NEW_FUND)[5:7] == (123_456_789, "USD")
    assert repo.create_fund(conn, NEW_FUND) is None  # duplicate id
    assert repo.update_commitment(conn, "T-1", 200_000_000, "EUR")[5:7] == (200_000_000, "EUR")
    assert repo.update_commitment(conn, "T-1", None, None)[5:7] == (None, None)
    assert repo.update_commitment(conn, "NOPE", 1, "USD") is None


def test_writes_leave_the_legacy_text_alone(conn_before_drop):
    """Before the drop, this code neither fills nor clears the text column: it had to be
    ignoring the column completely for the drop to be safe under it."""
    conn = conn_before_drop
    repo.update_commitment(conn, "F-1004", 200_000_000, "EUR")
    assert legacy_text(conn, "F-1004") == "$15,000,000 USD"
    repo.create_fund(conn, NEW_FUND)
    assert legacy_text(conn, "T-1") is None


def test_final_schema_holds_the_csv_as_typed_money(conn):
    rows = conn.execute(
        "SELECT currency, count(*), sum(commitment_cents) FROM funds GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()
    assert rows == [
        ("USD", 415, 452_525_001_111),
        (None, 25, None),
        ("GBP", 22, 16_575_000_000),
        ("EUR", 20, 38_400_000_000),
        ("JPY", 18, 1_612_500_000_000),
    ]
