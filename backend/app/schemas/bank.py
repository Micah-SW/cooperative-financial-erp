import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.ledger import validate_decimal_scale_2


class SuspenseDepositCreate(BaseModel):
    bank_reference: str = Field(..., min_length=3, max_length=100)
    amount: Decimal
    statement_date: date | None = None
    deposit_date: date | None = None
    narrative: str | None = Field(None, max_length=255)

    @field_validator("amount", mode="before")
    @classmethod
    def val_amount(cls, v: Any) -> Decimal:
        d = validate_decimal_scale_2(v, "amount")
        if d <= Decimal("0.00"):
            raise ValueError("amount must be greater than zero.")
        return d

    @model_validator(mode="after")
    def resolve_date(self) -> "SuspenseDepositCreate":
        if not self.deposit_date and not self.statement_date:
            self.deposit_date = date.today()
            self.statement_date = date.today()
        elif self.deposit_date and not self.statement_date:
            self.statement_date = self.deposit_date
        elif self.statement_date and not self.deposit_date:
            self.deposit_date = self.statement_date
        return self


class SuspenseReconcileRequest(BaseModel):
    member_id: uuid.UUID | None = None
    split_member_amount: Decimal | None = None
    split_operating_amount: Decimal | None = None
    property_id: uuid.UUID | None = None
    unit_id: uuid.UUID | None = None
    tenant_name: str | None = None
    resolved_by_slip: str | None = None
    notes: str | None = None

    @field_validator("split_member_amount", "split_operating_amount", mode="before")
    @classmethod
    def val_split(cls, v: Any) -> Decimal | None:
        if v is None:
            return None
        return validate_decimal_scale_2(v, "split_amount")


class SuspenseDepositResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bank_reference: str
    amount: Decimal
    statement_date: date
    deposit_date: date | None = None
    narrative: str | None = None
    status: str
    journal_entry_id: uuid.UUID | None = None
    reconciled_journal_entry_id: uuid.UUID | None = None
    reconciled_to_type: str | None = None
    reconciled_to_id: uuid.UUID | None = None
    resolved_by_slip: str | None = None
    created_at: datetime


class BankAccountCreate(BaseModel):
    bank_name: str = Field(..., min_length=2, max_length=100)
    account_number: str = Field(..., min_length=5, max_length=50)
    account_holder: str = Field(..., min_length=2, max_length=100)
    branch: str = Field(..., min_length=2, max_length=100)
    account_id: uuid.UUID | None = None


class BankAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bank_name: str
    account_number: str
    account_holder: str
    branch: str
    account_id: uuid.UUID | None = None
    is_active: bool
    created_at: datetime


# Backwards compatibility and schema aliases
BankStatementLineCreate = SuspenseDepositCreate
BankStatementLineResponse = SuspenseDepositResponse
BankReconciliationRequest = SuspenseReconcileRequest
SuspenseResolutionRequest = SuspenseReconcileRequest

