import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import ProjectStatus
from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.fund import Fund
    from app.models.user import User


class Project(CoopBase):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PLANNING', 'UNDER_CONSTRUCTION', 'OPERATIONAL', 'COMPLETED', 'SUSPENDED')",
            name="ck_projects_status",
        ),
        CheckConstraint("budget >= 0", name="ck_projects_budget"),
        CheckConstraint("budget = round(budget, 2)", name="ck_projects_budget_scale_2"),
        CheckConstraint("spent >= 0", name="ck_projects_spent"),
        CheckConstraint("spent = round(spent, 2)", name="ck_projects_spent_scale_2"),
        CheckConstraint(
            "target_completion_date IS NULL OR target_completion_date >= start_date",
            name="ck_projects_dates",
        ),
        Index("ix_projects_status", "status"),
        Index("ix_projects_fund_id", "fund_id"),
        {"schema": "coop"},
    )

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default=ProjectStatus.PLANNING.value, server_default=text("'PLANNING'"), nullable=False
    )
    fund_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.funds.id", ondelete="RESTRICT"), nullable=True
    )
    budget: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    spent: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    target_completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    fund: Mapped["Fund | None"] = relationship("Fund")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
