import csv

import pytest

from api.commitment import format_commitment, is_unknown_label, parse_commitment
from api.config import CSV_PATH

# One example of every shape that occurs in data/funds.csv ...
SHAPES_IN_THE_CSV = [
    ("$15,000,000 USD", (1_500_000_000, "USD")),
    ("$10,000,000.25 USD", (1_000_000_025, "USD")),
    ("$25,000,000.50 USD", (2_500_000_050, "USD")),
    ("£12,500,000 GBP", (1_250_000_000, "GBP")),
    ("€40,000,000 EUR", (4_000_000_000, "EUR")),
    ("¥1,125,000,000 JPY", (112_500_000_000, "JPY")),  # x100 like everything else
    ("USD 10,000,000", (1_000_000_000, "USD")),  # code first
    ("$500,000", (50_000_000, "USD")),  # bare $ means USD
    ("1250000 USD", (125_000_000, "USD")),  # no symbol, no separators
    ("~$1,000,000 USD", (100_000_000, "USD")),  # approximate marker dropped
    ("$3,000,000 usd", (300_000_000, "USD")),  # lowercase code
    ("  $1,250,000 USD  ", (125_000_000, "USD")),  # padded
    ("Not reported", None),
    ("Undisclosed", None),
    ("TBD", None),
    (None, None),
]

# ... and inputs the CSV does not contain but a user could type into the edit box.
OTHER_INPUTS = [
    ("", None),
    ("   ", None),
    ("\t$1 USD\n", (100, "USD")),  # ASCII whitespace is trimmed
    ("\u00a0$1 USD", None),  # non-breaking space is not: parsing is ASCII-only by design
    ("$1 U\u017fD", None),  # "ſ" upper-cases to "S" in Unicode; it must not become USD
    ("~ $2 USD", (200, "USD")),
    ("USD10", None),  # a leading code needs a space
    ("10USD", (1_000, "USD")),
    ("$0 USD", (0, "USD")),
    ("$1.5 USD", (150, "USD")),  # one decimal place is tenths
    ("€1,000", (100_000, "EUR")),  # symbol alone is enough for non-$ too
    ("1,000,000", None),  # an amount with no currency is not a commitment
    ("$100 EUR", None),  # symbol and code disagree
    ("USD 100 EUR", None),
    ("CAD 100", None),  # unsupported currency
    ("$1,00 USD", None),  # malformed grouping
    ("$1.234 USD", None),  # finer than a cent
    ("-$100 USD", None),
    ("$1e6 USD", None),
    ("$99,999,999,999,999,999,999 USD", None),  # would overflow bigint
]


@pytest.mark.parametrize("text, expected", SHAPES_IN_THE_CSV + OTHER_INPUTS)
def test_parse_commitment(text, expected):
    assert parse_commitment(text) == expected


def test_every_csv_value_is_either_parsed_or_a_known_unknown():
    """Nothing in the real data falls through to None by accident."""
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        values = [row["commitment"] for row in csv.DictReader(f)]
    unknown = {v for v in values if parse_commitment(v) is None}
    assert unknown == {"", "Not reported", "Undisclosed", "TBD"}
    assert sum(parse_commitment(v) is not None for v in values) == 475


@pytest.mark.parametrize(
    "cents, currency, expected",
    [
        (1_500_000_000, "USD", "$15,000,000 USD"),
        (1_000_000_025, "USD", "$10,000,000.25 USD"),
        (2_500_000_050, "USD", "$25,000,000.50 USD"),
        (5, "USD", "$0.05 USD"),
        (0, "USD", "$0 USD"),
        (1_250_000_000, "GBP", "£12,500,000 GBP"),
        (4_000_000_000, "EUR", "€40,000,000 EUR"),
        (112_500_000_000, "JPY", "¥1,125,000,000 JPY"),
        (None, None, None),
    ],
)
def test_format_commitment(cents, currency, expected):
    assert format_commitment(cents, currency) == expected


def test_format_then_parse_is_lossless_for_every_csv_value():
    """The derived display string means exactly what the structured columns say."""
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        parsed = {parse_commitment(row["commitment"]) for row in csv.DictReader(f)} - {None}
    assert len(parsed) > 50
    for cents, currency in parsed:
        assert parse_commitment(format_commitment(cents, currency)) == (cents, currency)


@pytest.mark.parametrize("text", [None, "", "  ", "TBD", "tbd", "Undisclosed", " Not reported "])
def test_unknown_labels(text):
    assert is_unknown_label(text)
    assert parse_commitment(text) is None


@pytest.mark.parametrize("text", ["banana", "CAD 100", "$100 EUR", "1,000,000"])
def test_unparseable_text_is_not_an_unknown_label(text):
    assert not is_unknown_label(text)
    assert parse_commitment(text) is None
