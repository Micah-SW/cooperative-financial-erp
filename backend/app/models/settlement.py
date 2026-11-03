"""
Member Settlement Domain Model.

Entity: MemberSettlement
Schema: coop.member_settlements
Module: Member / Finance
Decoupled Financial Settlement Aggregate for Member Exits and Withdrawals.
"""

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

from app.core.enums import SettlementStatus, SettlementType
from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.ledger import JournalEntry
    from app.models.member import Member
    from app.models.user import User


class MemberSettlement(CoopBase):
    """
    Decoupled Financial Settlement Aggregate for Member Exits and Withdrawals.

    Invariants:
        - Independent from Member.status (does NOT automatically exit members or mark paid upon exit)
        - Amounts are fixed-point Decimal NUMERIC(15,2) >= 0.00
        - paid_amount <= total_approved_amount
        - Status flow: OPEN -> PENDING_APPROVAL -> APPROVED -> (PARTIALLY_PAID) -> PAID, or CANCELLED
        - Approver cannot be creator (Maker-Checker)
        - Linked to posted double-entry journal entry upon disbursement
    """

    __tablename__ = "member_settlements"
    __table_args__ = (
        CheckConstraint(
            "status IN ('OPEN', 'PENDING_APPROVAL', 'APPROVED', 'PARTIALLY_PAID', 'PAID', 'CANCELLED')",
            name="ck_member_settlements_status",
        ),
        CheckConstraint(
            "settlement_type IN ('EXIT_SETTLEMENT', 'PARTIAL_WITHDRAWAL')",
            name="ck_member_settlements_type",
        ),
        CheckConstraint(
            "total_approved_amount >= 0",
            name="ck_member_settlements_approved_amount_positive",
        ),
        CheckConstraint(
            "paid_amount >= 0 AND paid_amount <= total_approved_amount",
            name="ck_member_settlements_paid_amount_bounds",
        ),
        Index("ix_member_settlements_member_id", "member_id"),
        Index("ix_member_settlements_status", "status"),
        Index("ix_member_settlements_created_at", "created_at"),
        {"schema": "coop"},
    )

    member_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("coop.members.id", ondelete="RESTRICT"),
        nullable=False,
    )
    settlement_type: Mapped[str] = mapped_column(
        String(30),
        default=SettlementType.EXIT_SETTLEMENT.value,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        default=SettlementStatus.OPEN.value,
        nullable=False,
    )
    total_approved_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        nullable=False,
    )
    paid_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    waiting_period_end_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("coop.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("coop.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    disbursed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("coop.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("coop.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
        unique=True,
    )

    # Relationships
    member: Mapped["Member"] = relationship("Member", foreign_keys=[member_id])
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    approver: Mapped["User | None"] = relationship("User", foreign_keys=[approved_by])
    disburser: Mapped["User | None"] = relationship("User", foreign_keys=[disbursed_by])
    journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry", foreign_keys=[journal_entry_id])
