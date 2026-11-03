import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.ledger import validate_decimal_scale_2


class ContributionCreate(BaseModel):
    member_id: uuid.UUID
    contribution_date: date
    member_amount: Decimal = Field(..., description="Member equity amount (ETB 300.00 standard)")
    operating_amount: Decimal = Field(..., description="Operating contribution amount (ETB 50.00 standard)")
    bank_reference: str = Field(..., min_length=3, max_length=100)
    period_label: str | None = Field(None, max_length=50)
    notes: str | None = None

    @field_validator("member_amount", mode="before")
    @classmethod
    def val_member_amount(cls, v: Any) -> Decimal:
        d = validate_decimal_scale_2(v, "member_amount")
        if d <= Decimal("0.00"):
            raise ValueError("member_amount must be greater than zero.")
        return d

    @field_validator("operating_amount", mode="before")
    @classmethod
    def val_operating_amount(cls, v: Any) -> Decimal:
        d = validate_decimal_scale_2(v, "operating_amount")
        if d <= Decimal("0.00"):
            raise ValueError("operating_amount must be greater than zero.")
        return d


class ContributionVerify(BaseModel):
    notes: str | None = None


class ContributionReverse(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class ContributionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    member_id: uuid.UUID
    member_number: str | None = None
    member_name: str | None = None
    contribution_date: date
    member_amount: Decimal
    operating_amount: Decimal
    total_amount: Decimal
    bank_reference: str
    period_label: str | None = None
    status: str
    journal_entry_id: uuid.UUID | None = None
    verified_by: uuid.UUID | None = None
    verified_at: datetime | None = None
    verification_notes: str | None = None
    receipt_number: str | None = None
    notes: str | None = None
    created_at: datetime


# Backwards compatibility and schema aliases
ContributionVerifyRequest = ContributionVerify
ContributionReverseRequest = ContributionReverse
ContributionSummary = ContributionResponse

