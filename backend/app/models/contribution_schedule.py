import uuid
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.user import User


class ContributionSchedule(CoopBase):
    """Institutional contribution schedule calendar record (ETB 300 / 50 split)."""

    __tablename__ = "contribution_schedules"
    __table_args__ = (
        UniqueConstraint("fiscal_year", "cycle_index", name="uq_contribution_schedules_cycle"),
        CheckConstraint(
            "equity_amount >= 0 AND operating_amount >= 0 AND total_amount = (equity_amount + operating_amount)",
            name="ck_schedules_positive",
        ),
        Index("ix_contribution_schedules_due", "due_date"),
        {"schema": "coop"},
    )

    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    cycle_index: Mapped[int] = mapped_column(Integer, nullable=False)
    cycle_label: Mapped[str] = mapped_column(String(50), nullable=False)
    period_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    period_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    grace_period_days: Mapped[int] = mapped_column(
        Integer, default=15, server_default=text("15"), nullable=False
    )
    equity_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        default=Decimal("300.00"),
        server_default=text("300.00"),
        nullable=False,
    )
    operating_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        default=Decimal("50.00"),
        server_default=text("50.00"),
        nullable=False,
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        default=Decimal("350.00"),
        server_default=text("350.00"),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
