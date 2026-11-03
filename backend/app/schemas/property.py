import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.ledger import validate_decimal_scale_2


class PropertyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    address: str | None = None
    property_type: str = "COMMERCIAL"
    total_units: int = Field(default=1, ge=0)
    project_id: uuid.UUID | None = None
    acquisition_cost: Decimal = Decimal("0.00")
    notes: str | None = None

    @field_validator("acquisition_cost", mode="before")
    @classmethod
    def val_cost(cls, v: Any) -> Decimal:
        return validate_decimal_scale_2(v, "acquisition_cost")


class PropertyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None = None
    name: str
    property_type: str
    address: str
    total_units: int
    acquisition_cost: Decimal
    current_valuation: Decimal
    is_active: bool
    notes: str | None = None
    created_at: datetime


class RentalUnitCreate(BaseModel):
    unit_number: str | None = None
    unit_identifier: str | None = None
    unit_type: str | None = "COMMERCIAL_UNIT"
    floor_area_sqm: Decimal | None = None
    monthly_rent: Decimal = Decimal("0.00")
    tenant_name: str | None = None
    tenant_phone: str | None = None
    tenant_email: str | None = None
    lease_start: date | None = None
    lease_end: date | None = None
    is_occupied: bool = False
    notes: str | None = None

    @field_validator("monthly_rent", mode="before")
    @classmethod
    def val_rent(cls, v: Any) -> Decimal:
        return validate_decimal_scale_2(v, "monthly_rent")

    @model_validator(mode="after")
    def resolve_unit_number(self) -> "RentalUnitCreate":
        if not self.unit_number and not self.unit_identifier:
            raise ValueError("Either unit_number or unit_identifier must be provided.")
        if not self.unit_number and self.unit_identifier:
            self.unit_number = self.unit_identifier
        elif not self.unit_identifier and self.unit_number:
            self.unit_identifier = self.unit_number
        return self


class RentalUnitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    property_id: uuid.UUID
    unit_number: str
    unit_identifier: str | None = None
    unit_type: str | None = None
    floor_area_sqm: Decimal | None = None
    monthly_rent: Decimal
    is_occupied: bool
    tenant_name: str | None = None
    tenant_phone: str | None = None
    tenant_email: str | None = None
    lease_start: date | None = None
    lease_end: date | None = None
    notes: str | None = None
    created_at: datetime


class RentalIncomeCreate(BaseModel):
    property_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    rental_unit_id: uuid.UUID | None = None
    tenant_name: str = Field(..., min_length=2, max_length=150)
    amount: Decimal
    payment_date: date | None = None
    income_date: date | None = None
    payment_method: str = "BANK_DEPOSIT"
    bank_reference: str = Field(..., min_length=3, max_length=100)
    period_label: str | None = None
    notes: str | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def val_amount(cls, v: Any) -> Decimal:
        d = validate_decimal_scale_2(v, "amount")
        if d <= Decimal("0.00"):
            raise ValueError("amount must be greater than zero.")
        return d

    @model_validator(mode="after")
    def resolve_fields(self) -> "RentalIncomeCreate":
        if not self.unit_id and not self.rental_unit_id:
            raise ValueError("Either unit_id or rental_unit_id must be provided.")
        if not self.rental_unit_id and self.unit_id:
            self.rental_unit_id = self.unit_id
        elif not self.unit_id and self.rental_unit_id:
            self.unit_id = self.rental_unit_id

        if not self.payment_date and not self.income_date:
            self.payment_date = date.today()
        elif not self.payment_date and self.income_date:
            self.payment_date = self.income_date
        return self


class RentalIncomeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    property_id: uuid.UUID
    rental_unit_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    tenant_name: str
    amount: Decimal
    payment_date: date
    payment_method: str
    bank_reference: str
    period_label: str | None = None
    journal_entry_id: uuid.UUID | None = None
    notes: str | None = None
    created_at: datetime


class LeaseCreate(BaseModel):
    rental_unit_id: uuid.UUID
    tenant_name: str = Field(..., min_length=2, max_length=150)
    tenant_phone: str | None = None
    tenant_email: str | None = None
    start_date: date
    end_date: date | None = None
    monthly_rent: Decimal
    deposit_amount: Decimal = Decimal("0.00")
    terms: str | None = None

    @field_validator("monthly_rent", "deposit_amount", mode="before")
    @classmethod
    def val_dec(cls, v: Any) -> Decimal:
        return validate_decimal_scale_2(v, "lease_amount")


class LeaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rental_unit_id: uuid.UUID
    tenant_name: str
    tenant_phone: str | None = None
    tenant_email: str | None = None
    start_date: date
    end_date: date | None = None
    monthly_rent: Decimal
    deposit_amount: Decimal
    is_active: bool
    created_at: datetime

