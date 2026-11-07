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
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import ContributionStatus
from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.bank_account import BankAccount
    from app.models.contribution_schedule import ContributionSchedule
    from app.models.ledger import JournalEntry
    from app.models.member import Member
    from app.models.user import User


class Contribution(CoopBase):
    __tablename__ = "contributions"
    __table_args__ = (
        UniqueConstraint("bank_reference", name="uq_contributions_bank_reference"),
        UniqueConstraint("journal_entry_id", name="uq_contributions_journal_entry_id"),
        CheckConstraint("member_amount >= 0", name="ck_contributions_member_amount"),
        CheckConstraint("operating_amount >= 0", name="ck_contributions_operating_amount"),
        CheckConstraint("total_amount > 0", name="ck_contributions_total_positive"),
        CheckConstraint("total_amount = (member_amount + operating_amount)", name="ck_contributions_total_split"),
        CheckConstraint(
            "member_amount = round(member_amount, 2) AND operating_amount = round(operating_amount, 2) AND total_amount = round(total_amount, 2)",
            name="ck_contributions_scale_2",
        ),
        CheckConstraint("status IN ('RECORDED', 'VERIFIED', 'DISPUTED')", name="ck_contributions_status"),
        Index("ix_contributions_member_id", "member_id"),
        Index("ix_contributions_date", text("contribution_date DESC")),
        Index("ix_contributions_status", "status"),
        Index("ix_contributions_bank_ref", "bank_reference"),
        Index(
            "uq_contributions_receipt_number",
            "receipt_number",
            unique=True,
            postgresql_where=text("receipt_number IS NOT NULL"),
            sqlite_where=text("receipt_number IS NOT NULL"),
        ),
        {"schema": "coop"},
    )

    member_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.members.id", ondelete="RESTRICT"), nullable=False
    )
    contribution_date: Mapped[date] = mapped_column(Date, nullable=False)
    member_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    operating_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    bank_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.bank_accounts.id", ondelete="RESTRICT"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default=ContributionStatus.RECORDED.value, server_default=text("'RECORDED'"), nullable=False
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    period_label: Mapped[str | None] = mapped_column(String(50), nullable=True)
    schedule_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.contribution_schedules.id", ondelete="RESTRICT"), nullable=True
    )
    receipt_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    receipt_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    receipt_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    qr_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.journal_entries.id", ondelete="RESTRICT"), unique=True, nullable=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    member: Mapped["Member"] = relationship("Member")
    schedule: Mapped["ContributionSchedule | None"] = relationship("ContributionSchedule")
    bank_account: Mapped["BankAccount | None"] = relationship("BankAccount")
    verifier: Mapped["User | None"] = relationship("User", foreign_keys=[verified_by])
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry")
