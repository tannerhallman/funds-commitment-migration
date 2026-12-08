from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from .commitment import (
    MAX_CENTS,
    SUPPORTED_CURRENCIES,
    format_commitment,
    is_unknown_label,
    parse_commitment,
)


class Fund(BaseModel):
    fund_id: str
    fund_name: str
    manager: str
    strategy: str
    vintage_year: int
    # The structured commitment: hundredths of the major unit, and an ISO 4217 code.
    # Both null means the commitment is unknown.
    commitment_cents: int | None
    currency: str | None
    # Deprecated display string, kept so clients built before step 4 keep working. It is
    # derived from the two fields above, e.g. "$1,200,000 USD".
    commitment: str | None
    reported_at: date


class ResolvedCommitment(BaseModel):
    text: str | None  # what goes in the legacy text column
    cents: int | None
    currency: str | None


class CommitmentInput(BaseModel):
    """A commitment can be sent either way:

      * structured: {"commitment_cents": 120000000, "currency": "USD"}, or both null
      * legacy text: {"commitment": "$1,200,000 USD"}, as before step 4

    Unknown fields are rejected rather than silently dropped: a client built against a
    newer API version gets a 422 from an older instance instead of a silent no-op.
    """

    model_config = ConfigDict(extra="forbid")

    commitment: str | None = None
    commitment_cents: int | None = Field(default=None, ge=0, le=MAX_CENTS)
    currency: str | None = None

    def resolve_commitment(self) -> ResolvedCommitment:
        """Raises ValueError with a client-facing message if the input is not usable."""
        sent = self.model_fields_set
        if {"commitment_cents", "currency"} & sent:
            if "commitment" in sent:
                raise ValueError("send either commitment or commitment_cents + currency, not both")
            if (self.commitment_cents is None) != (self.currency is None):
                raise ValueError("commitment_cents and currency must be given together")
            if self.currency is not None and self.currency not in SUPPORTED_CURRENCIES:
                raise ValueError(f"currency must be one of {', '.join(sorted(SUPPORTED_CURRENCIES))}")
            return ResolvedCommitment(
                text=format_commitment(self.commitment_cents, self.currency),
                cents=self.commitment_cents,
                currency=self.currency,
            )

        # Legacy text. It is stored as typed, because instances still on step 3 read it.
        parsed = parse_commitment(self.commitment)
        if parsed is not None:
            return ResolvedCommitment(text=self.commitment, cents=parsed[0], currency=parsed[1])
        if is_unknown_label(self.commitment):
            return ResolvedCommitment(text=self.commitment, cents=None, currency=None)
        # Before step 4 any text was stored and echoed back. Now that reads come from the
        # structured columns, text we cannot understand would silently read back as
        # "unknown", so it is refused instead.
        raise ValueError(
            f"could not read {self.commitment!r} as a commitment; expected something like "
            f"'$1,200,000 USD' ({', '.join(sorted(SUPPORTED_CURRENCIES))})"
        )


class FundCreate(CommitmentInput):
    fund_id: str = Field(min_length=1)
    fund_name: str = Field(min_length=1)
    manager: str = Field(min_length=1)
    strategy: str = Field(min_length=1)
    vintage_year: int
    reported_at: date


class CommitmentUpdate(CommitmentInput):
    pass
