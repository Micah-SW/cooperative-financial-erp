import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import FundType
from app.schemas.ledger import validate_decimal_scale_2


class FundCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    fund_type: FundType
    description: str = Field(..., max_length=255)
    initial_balance: Decimal = Decimal("0.00")

    @field_validator("initial_balance", mode="before")
    @classmethod
    def val_initial_balance(cls, v: Any) -> Decimal:
        return validate_decimal_scale_2(v, "initial_balance")


class FundResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    fund_type: str
    description: str
    current_balance: Decimal
    reconciled: bool | None = None
    variance: Decimal | None = None
    is_active: bool
    created_at: datetime


class FundTransferCreate(BaseModel):
    request_id: uuid.UUID | None = None
    source_fund_id: uuid.UUID
    destination_fund_id: uuid.UUID
    amount: Decimal
    description: str = Field(..., min_length=3, max_length=500)
    transfer_date: date | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def val_amount(cls, v: Any) -> Decimal:
        d = validate_decimal_scale_2(v, "amount")
        if d <= Decimal("0.00"):
            raise ValueError("amount must be greater than zero.")
        return d


class FundTransferResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_fund_id: uuid.UUID
    destination_fund_id: uuid.UUID
    amount: Decimal
    transfer_date: date
    description: str
    journal_entry_id: uuid.UUID | None = None
    created_by: uuid.UUID
    created_at: datetime
