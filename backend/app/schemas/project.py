import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import ProjectStatus
from app.schemas.ledger import validate_decimal_scale_2


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: str | None = None
    budget: Decimal = Field(default=Decimal("0.00"))
    status: str = ProjectStatus.PLANNING.value
    fund_id: uuid.UUID | None = None
    start_date: date | None = None
    target_completion_date: date | None = None
    notes: str | None = None

    @field_validator("budget", mode="before")
    @classmethod
    def val_budget(cls, v: Any) -> Decimal:
        return validate_decimal_scale_2(v, "budget")


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    budget: Decimal | None = None
    status: str | None = None
    target_completion_date: date | None = None
    completion_date: date | None = None
    notes: str | None = None

    @field_validator("budget", mode="before")
    @classmethod
    def val_budget(cls, v: Any) -> Decimal | None:
        if v is None:
            return None
        return validate_decimal_scale_2(v, "budget")


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None = None
    status: str
    fund_id: uuid.UUID | None = None
    budget: Decimal
    spent: Decimal = Decimal("0.00")
    actual_cost: Decimal | None = None
    start_date: date
    target_completion_date: date | None = None
    completion_date: date | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime | None = None
