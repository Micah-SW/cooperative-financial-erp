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
from sqlalchemy.orm import Mapped, mapped_column, relationship, synonym

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.bank_account import BankAccount
    from app.models.bank_statement_batch import BankStatementBatch, BankStatementSplit
    from app.models.ledger import JournalEntry
    from app.models.user import User


class BankStatementLine(CoopBase):
    __tablename__ = "bank_statement_lines"
    __table_args__ = (
        UniqueConstraint("journal_entry_id", name="uq_bank_statement_lines_journal_entry_id"),
        UniqueConstraint("bank_reference", name="uq_bank_statement_lines_bank_reference"),
        CheckConstraint("amount > 0", name="ck_bank_statement_lines_amount"),
        CheckConstraint("amount = round(amount, 2)", name="ck_bank_statement_lines_scale_2"),
        CheckConstraint(
            "status IN ('UNRECONCILED', 'MATCHED', 'SUSPENSE', 'RESOLVED', 'RECONCILED')",
            name="ck_bank_statement_lines_status",
        ),
        CheckConstraint(
            "matched_entity_type IS NULL OR matched_entity_type IN ('CONTRIBUTION', 'RENTAL', 'EXPENSE', 'TRANSFER', 'SUSPENSE', 'MEMBER', 'TENANT')",
            name="ck_bank_statement_lines_matched_type",
        ),
        Index("ix_bank_statement_lines_bank_account", "bank_account_id"),
        Index("ix_bank_statement_lines_date", text("statement_date DESC")),
        Index("ix_bank_statement_lines_bank_ref", "bank_reference"),
        Index("ix_bank_statement_lines_status", "status"),
        Index("ix_bank_statement_lines_matched", "matched_entity_type", "matched_entity_id"),
        {"schema": "coop"},
    )

    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.bank_accounts.id", ondelete="RESTRICT"), nullable=True
    )
    statement_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    bank_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    narrative: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="UNRECONCILED", server_default=text("'UNRECONCILED'"), nullable=False
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.bank_statement_batches.id", ondelete="RESTRICT"), nullable=True
    )
    match_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    match_rule_applied: Mapped[str | None] = mapped_column(String(50), nullable=True)
    suggested_entity_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    suggested_entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    matched_entity_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    matched_entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    reconciled_to_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    reconciled_to_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    resolved_by_slip: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reconciled_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=True
    )
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reconciliation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.journal_entries.id", ondelete="RESTRICT"), unique=True, nullable=True
    )
    reconciled_journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.journal_entries.id", ondelete="RESTRICT"), nullable=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    bank_account: Mapped["BankAccount | None"] = relationship("BankAccount")
    batch: Mapped["BankStatementBatch | None"] = relationship("BankStatementBatch", back_populates="lines")
    splits: Mapped[list["BankStatementSplit"]] = relationship("BankStatementSplit", back_populates="statement_line")
    reconciler: Mapped["User | None"] = relationship("User", foreign_keys=[reconciled_by])
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    journal_entry: Mapped["JournalEntry | None"] = relationship(
        "JournalEntry", foreign_keys=[journal_entry_id]
    )
    reconciled_journal_entry: Mapped["JournalEntry | None"] = relationship(
        "JournalEntry", foreign_keys=[reconciled_journal_entry_id]
    )

    deposit_date = synonym("statement_date")


BankSuspenseDeposit = BankStatementLine
