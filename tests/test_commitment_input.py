"""Step 4: what the API accepts for a commitment, and what it stores for each."""

import pytest
from pydantic import ValidationError

from api.schemas import CommitmentUpdate


def resolve(**body):
    r = CommitmentUpdate(**body).resolve_commitment()
    return r.text, r.cents, r.currency


def test_structured_input_also_produces_the_legacy_text():
    assert resolve(commitment_cents=120_000_000, currency="USD") == ("$1,200,000 USD", 120_000_000, "USD")


def test_structured_null_clears_everything():
    assert resolve(commitment_cents=None, currency=None) == (None, None, None)


def test_legacy_text_is_stored_as_typed_and_parsed():
    assert resolve(commitment="USD 10,000,000") == ("USD 10,000,000", 1_000_000_000, "USD")
    assert resolve(commitment="~$5,000,000 USD") == ("~$5,000,000 USD", 500_000_000, "USD")


@pytest.mark.parametrize("text", [None, "", "TBD", "Undisclosed", "Not reported"])
def test_legacy_unknown_is_accepted_as_unknown(text):
    assert resolve(commitment=text) == (text, None, None)


@pytest.mark.parametrize(
    "body",
    [
        {"commitment": "banana"},  # would silently read back as unknown
        {"commitment": "CAD 100"},  # unsupported currency
        {"commitment": "$100 EUR"},  # contradictory
        {"commitment_cents": 100},  # amount without currency
        {"currency": "USD"},  # currency without amount
        {"commitment_cents": 100, "currency": "CAD"},
        {"commitment_cents": 100, "currency": "usd"},
        {"commitment": "$1 USD", "commitment_cents": 100, "currency": "USD"},  # both forms
    ],
)
def test_unusable_input_is_refused(body):
    with pytest.raises(ValueError):
        resolve(**body)


@pytest.mark.parametrize(
    "body",
    [
        {"commitment_cents": -1, "currency": "USD"},
        {"commitment_cents": 2**63, "currency": "USD"},
        {"commitment_cents": 1.5, "currency": "USD"},
        {"amount": 100},  # unknown field
    ],
)
def test_malformed_input_fails_validation(body):
    with pytest.raises(ValidationError):
        CommitmentUpdate(**body)
