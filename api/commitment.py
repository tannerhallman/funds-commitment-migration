"""Parse the legacy free-text commitment ("$1,200,000 USD") into (cents, currency).

Decisions, all visible in tests/test_commitment.py:

  * Amounts are stored as hundredths of the major unit for every currency, including
    JPY, so the column means the same thing on every row: amount = commitment_cents / 100.
  * The currency comes from a 3-letter code before or after the amount, or from the
    symbol when there is no code. A bare "$" is read as USD.
  * A leading "~" (approximate) is dropped; the amount is kept.
  * Anything else ("TBD", "Undisclosed", blank, an unsupported or contradictory
    currency, a negative or sub-cent amount) is unknown and parses to None. We never
    guess at money.

migrations/0003 carries a frozen SQL copy of these rules for the backfill;
tests/test_backfill.py holds the two implementations to the same answers.

From step 4 the structured columns are the source of truth and the text is derived from
them: format_commitment() renders the display string that older clients still expect.
"""

import re

SYMBOL_CURRENCY = {"$": "USD", "£": "GBP", "€": "EUR", "¥": "JPY"}
SUPPORTED_CURRENCIES = frozenset(SYMBOL_CURRENCY.values())
MAX_CENTS = 2**63 - 1  # bigint
_CURRENCY_SYMBOL = {code: symbol for symbol, code in SYMBOL_CURRENCY.items()}

# Text that means "we do not know the commitment". Accepted on input and stored as NULL.
UNKNOWN_LABELS = frozenset({"", "not reported", "undisclosed", "tbd"})

# Whitespace and letters are matched as ASCII only, so the SQL copy in the backfill
# migration can match this byte for byte without depending on the database's locale.
_SPACE = " \t\n\r\f\v"
_PATTERN = re.compile(
    r"""
    ^
    (?: (?P<prefix>[A-Za-z]{3}) \s+ )?
    (?P<symbol>[$£€¥])? \s*
    (?P<whole> [0-9]{1,3}(?:,[0-9]{3})+ | [0-9]+ )
    (?: \. (?P<fraction>[0-9]{1,2}) )?
    (?: \s* (?P<suffix>[A-Za-z]{3}) )?
    \Z
    """,
    re.VERBOSE | re.ASCII,
)


def parse_commitment(text: str | None) -> tuple[int, str] | None:
    """Return (commitment_cents, currency), or None when the commitment is unknown."""
    if text is None:
        return None
    s = text.strip(_SPACE)
    if s.startswith("~"):
        s = s[1:].lstrip(_SPACE)
    m = _PATTERN.match(s)
    if m is None:
        return None

    stated = {
        m["prefix"] and m["prefix"].upper(),
        m["suffix"] and m["suffix"].upper(),
        SYMBOL_CURRENCY.get(m["symbol"]),
    } - {None}
    if len(stated) != 1:  # no currency at all, or symbol and code disagree
        return None
    (currency,) = stated
    if currency not in SUPPORTED_CURRENCIES:
        return None

    cents = int(m["whole"].replace(",", "")) * 100 + int((m["fraction"] or "").ljust(2, "0"))
    if cents > MAX_CENTS:
        return None
    return cents, currency


def is_unknown_label(text: str | None) -> bool:
    return text is None or text.strip(_SPACE).lower() in UNKNOWN_LABELS


def format_commitment(cents: int | None, currency: str | None) -> str | None:
    """Render the canonical display string, e.g. (120000000, "USD") -> "$1,200,000 USD".

    It is the shape most of the original data already had, and parse_commitment() reads
    it back to exactly the same (cents, currency).
    """
    if cents is None or currency is None:
        return None
    whole, fraction = divmod(cents, 100)
    amount = f"{whole:,}" + (f".{fraction:02d}" if fraction else "")
    return f"{_CURRENCY_SYMBOL.get(currency, '')}{amount} {currency}"
