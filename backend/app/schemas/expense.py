import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.ledger import validate_decimal_scale_2


class ExpenseCreate(BaseModel):
    fund_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    property_id: uuid.UUID | None = None
    category: str
    amount: Decimal
    expense_date: date
    vendor: str = Field(..., min_length=2, max_length=150)
    description: str = Field(..., min_length=3, max_length=500)
    receipt_reference: str | None = None
    receipt_url: str | None = None
    notes: str | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def val_amount(cls, v: Any) -> Decimal:
        d = validate_decimal_scale_2(v, "amount")
        if d <= Decimal("0.00"):
            raise ValueError("amount must be greater than zero.")
        return d


class ExpenseApproveRequest(BaseModel):
    notes: str | None = None


class ExpenseRejectRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class ExpenseDisburseRequest(BaseModel):
    disbursement_date: date | None = None
    bank_account_id: uuid.UUID | None = None
    bank_reference: str | None = None


class ExpenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    voucher_number: str | None = None
    fund_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    property_id: uuid.UUID | None = None
    category: str
    amount: Decimal
    expense_date: date
    vendor: str
    description: str
    receipt_reference: str | None = None
    receipt_url: str | None = None
    status: str
    notes: str | None = None
    rejection_reason: str | None = None
    created_by: uuid.UUID
    submitted_by: uuid.UUID | None = None
    submitted_at: datetime | None = None
    approved_by: uuid.UUID | None = None
    approved_at: datetime | None = None
    disbursed_by: uuid.UUID | None = None
    disbursed_at: datetime | None = None
    bank_account_id: uuid.UUID | None = None
    journal_entry_id: uuid.UUID | None = None
    created_at: datetime


class ExpenseItemCreate(BaseModel):
    item_description: str = Field(..., min_length=2, max_length=255)
    quantity: Decimal = Decimal("1.00")
    unit_price: Decimal
    total_price: Decimal | None = None

    @field_validator("quantity", "unit_price", "total_price", mode="before")
    @classmethod
    def val_dec(cls, v: Any) -> Decimal | None:
        if v is None:
            return None
        return validate_decimal_scale_2(v, "item_amount")


class ExpenseItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    expense_id: uuid.UUID
    item_description: str
    quantity: Decimal
    unit_price: Decimal
    total_price: Decimal
    created_at: datetime

