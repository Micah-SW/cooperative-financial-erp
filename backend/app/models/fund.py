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
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.ledger import JournalEntry
    from app.models.user import User


class Fund(CoopBase):
    __tablename__ = "funds"
    __table_args__ = (
        UniqueConstraint("name", name="uq_funds_name"),
        CheckConstraint(
            "fund_type IN ('MEMBER_EQUITY', 'OPERATING', 'PROJECT', 'RENTAL_INCOME', 'RESERVE')",
            name="ck_funds_type",
        ),
        CheckConstraint("current_balance >= 0", name="ck_funds_current_balance_non_negative"),
        CheckConstraint("current_balance = round(current_balance, 2)", name="ck_funds_current_balance_scale_2"),
        Index("ix_funds_name", "name"),
        Index("ix_funds_type", "fund_type"),
        Index("ix_funds_is_active", "is_active"),
        {"schema": "coop"},
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    fund_type: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    current_balance: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )


class FundTransfer(CoopBase):
    __tablename__ = "fund_transfers"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_fund_transfers_amount"),
        CheckConstraint("amount = round(amount, 2)", name="ck_fund_transfers_scale_2"),
        CheckConstraint("source_fund_id <> destination_fund_id", name="ck_fund_transfers_distinct"),
        Index("ix_fund_transfers_source", "source_fund_id"),
        Index("ix_fund_transfers_destination", "destination_fund_id"),
        Index("ix_fund_transfers_date", text("transfer_date DESC")),
        {"schema": "coop"},
    )

    source_fund_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.funds.id", ondelete="RESTRICT"), nullable=False
    )
    destination_fund_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.funds.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    transfer_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.journal_entries.id", ondelete="RESTRICT"), unique=True, nullable=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    source_fund: Mapped["Fund"] = relationship("Fund", foreign_keys=[source_fund_id])
    destination_fund: Mapped["Fund"] = relationship("Fund", foreign_keys=[destination_fund_id])
    journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
