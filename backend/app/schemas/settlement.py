"""
Member Settlement Pydantic Schemas.

Module: Member / Finance
Enforces:
    - Fixed-point Decimal scale-2 precision
    - UBR-1: Explicit total_approved_amount requirement
    - UBR-8: SettlementType validation
    - Non-negative disbursement amounts
"""

import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
)

from app.core.enums import SettlementStatus, SettlementType

MAX_MONETARY_VALUE = Decimal("999999999999.99")
SCALE_2_TOLERANCE = Decimal("0.01")


def validate_positive_decimal_scale_2(v: Any, field_name: str) -> Decimal:
    """Validate that a monetary value is finite, strictly positive, with scale <= 2."""
    if isinstance(v, float):
        raise ValueError(f"Float type forbidden for monetary field '{field_name}'. Use string or Decimal.")  # noqa: TRY004
    try:
        d = Decimal(str(v).strip())
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid monetary value for '{field_name}': '{v}'") from exc

    if not d.is_finite():
        raise ValueError(f"Monetary value for '{field_name}' must be finite, got '{v}'")
    if d <= Decimal("0.00"):
        raise ValueError(f"Monetary value for '{field_name}' must be strictly positive, got '{d}'")
    if d.as_tuple().exponent < -2:
        raise ValueError(f"Monetary value for '{field_name}' exceeds 2 decimal places: '{d}'")
    if d > MAX_MONETARY_VALUE:
        raise ValueError(f"Monetary value for '{field_name}' exceeds NUMERIC(15,2) limit: '{d}'")
    return d.quantize(SCALE_2_TOLERANCE)


class SettlementCreateRequest(BaseModel):
    """Input payload to initiate a member settlement."""

    model_config = ConfigDict(extra="forbid")

    member_id: uuid.UUID = Field(description="UUID of the exiting or withdrawing member")
    settlement_type: SettlementType = Field(
        default=SettlementType.EXIT_SETTLEMENT,
        description="Settlement type (EXIT_SETTLEMENT or PARTIAL_WITHDRAWAL)",
    )
    total_approved_amount: Decimal = Field(
        description="Explicitly approved total payout amount (UBR-1 fail-closed requirement)"
    )
    waiting_period_end_date: date | None = Field(
        default=None,
        description="Optional waiting period end date before disbursement is permitted",
    )
    notes: str | None = Field(
        default=None,
        max_length=1000,
        description="Optional justification / notes",
    )

    @field_validator("total_approved_amount", mode="before")
    @classmethod
    def validate_total_approved_amount(cls, v: Any) -> Decimal:
        return validate_positive_decimal_scale_2(v, "total_approved_amount")


class SettlementApproveRequest(BaseModel):
    """Input payload to approve a pending member settlement."""

    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(
        default=None,
        max_length=1000,
        description="Approval notes / board resolution reference",
    )


class SettlementDisburseRequest(BaseModel):
    """Input payload to disburse funds against an approved settlement."""

    model_config = ConfigDict(extra="forbid")

    amount: Decimal = Field(description="Disbursement amount in ETB")
    payment_date: date = Field(description="Bank disbursement date")
    bank_account_id: uuid.UUID | None = Field(
        default=None,
        description="Bank account UUID from which funds are disbursed",
    )
    bank_reference: str = Field(
        min_length=3,
        max_length=100,
        description="Bank transaction reference number or cheque number",
    )
    notes: str | None = Field(
        default=None,
        max_length=1000,
        description="Disbursement notes",
    )

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amount(cls, v: Any) -> Decimal:
        return validate_positive_decimal_scale_2(v, "amount")


class SettlementResponse(BaseModel):
    """Output representation of a member settlement aggregate."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    member_id: uuid.UUID
    member_number: str | None = None
    member_name: str | None = None
    settlement_type: SettlementType
    status: SettlementStatus
    total_approved_amount: Decimal
    paid_amount: Decimal
    waiting_period_end_date: date | None = None
    notes: str | None = None
    created_by: uuid.UUID
    approved_by: uuid.UUID | None = None
    approved_at: datetime | None = None
    disbursed_by: uuid.UUID | None = None
    paid_at: datetime | None = None
    journal_entry_id: uuid.UUID | None = None
    created_at: datetime

    @field_serializer("total_approved_amount", "paid_amount", when_used="json")
    def serialize_decimal(self, v: Decimal) -> str:
        return f"{v:.2f}"
