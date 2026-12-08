from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class Fund(BaseModel):
    fund_id: str
    fund_name: str
    manager: str
    strategy: str
    vintage_year: int
    commitment: str | None
    reported_at: date


class FundCreate(BaseModel):
    # Unknown fields are rejected rather than silently dropped: a client built against a
    # newer API version gets a 422 from an older instance instead of a silent no-op.
    model_config = ConfigDict(extra="forbid")

    fund_id: str = Field(min_length=1)
    fund_name: str = Field(min_length=1)
    manager: str = Field(min_length=1)
    strategy: str = Field(min_length=1)
    vintage_year: int
    commitment: str | None = None
    reported_at: date


class CommitmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commitment: str | None
