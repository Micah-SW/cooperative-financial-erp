"""
Double-Entry Ledger Domain Models (Option A from ADR-0001).

Entities:
    - Account: Chart of accounts classification
    - JournalEntry: Balanced header record of a financial transaction
    - JournalLine: Individual debit or credit line tagged with dimensions
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import AccountType, JournalEntryType, NormalBalance
from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.member import Member
    from app.models.user import User


class Account(CoopBase):
    """
    Approved Chart of Accounts entity.

    Determines the financial classification for balance sheet and income statement reporting.
    """

    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("code", name="uq_accounts_code"),
        CheckConstraint(
            "account_type IN ('ASSET', 'LIABILITY', 'EQUITY', 'REVENUE', 'EXPENSE')",
            name="ck_accounts_type",
        ),
        CheckConstraint(
            "normal_balance IN ('DEBIT', 'CREDIT')",
            name="ck_accounts_normal_balance",
        ),
        Index("ix_accounts_code", "code"),
        Index("ix_accounts_account_type", "account_type"),
        Index("ix_accounts_is_active", "is_active"),
        {"schema": "coop"},
    )

    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    account_type: Mapped[AccountType] = mapped_column(String(20), nullable=False)
    normal_balance: Mapped[NormalBalance] = mapped_column(String(10), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False,
    )

    # Relationships
    lines: Mapped[list["JournalLine"]] = relationship(
        "JournalLine",
        back_populates="account",
        passive_deletes="all",
    )


class JournalEntry(CoopBase):
    """
    Append-only header for a balanced double-entry financial posting.

    Invariants:
        - Immutable once created: protected against UPDATE, DELETE, and TRUNCATE.
        - Exactly balanced: sum(debit_amount) == sum(credit_amount) across lines.
        - Minimum 2 lines.
        - Unique idempotency_key prevents duplicate postings.
        - Reversals link to the original entry via reversal_of_entry_id (at most one per original).
    """

    __tablename__ = "journal_entries"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_journal_entries_idempotency_key"),
        CheckConstraint(
            "reversal_of_entry_id IS NULL OR reversal_of_entry_id <> id",
            name="ck_journal_entries_no_self_reversal",
        ),
        Index("ix_journal_entries_entry_date", text("entry_date DESC")),
        Index("ix_journal_entries_posted_at", text("posted_at DESC")),
        Index("ix_journal_entries_source", "source_type", "source_id"),
        Index("ix_journal_entries_entry_type", "entry_type"),
        Index("ix_journal_entries_created_by", "created_by"),
        Index(
            "uq_journal_entries_reversal_of",
            "reversal_of_entry_id",
            unique=True,
            postgresql_where=text("reversal_of_entry_id IS NOT NULL"),
            sqlite_where=text("reversal_of_entry_id IS NOT NULL"),
        ),
        {"schema": "coop"},
    )

    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    posted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    entry_type: Mapped[JournalEntryType] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    reversal_of_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("coop.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("coop.users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Relationships
    lines: Mapped[list["JournalLine"]] = relationship(
        "JournalLine",
        back_populates="journal_entry",
        order_by="JournalLine.line_no",
        passive_deletes="all",
    )
    reversed_entry: Mapped[Optional["JournalEntry"]] = relationship(
        "JournalEntry",
        remote_side="JournalEntry.id",
        foreign_keys=[reversal_of_entry_id],
        backref="reversal_entry",
    )
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])


class JournalLine(CoopBase):
    """
    Individual debit or credit line of a journal entry.

    Invariants:
        - Exactly one of debit_amount or credit_amount is > 0, and the other is 0.00.
        - debit_amount and credit_amount are NUMERIC(15, 2) >= 0.
        - Unique line_no per journal_entry_id.
        - Multi-dimensional tagging: account_id (required), fund_id, member_id, project_id, bank_account_id.
    """

    __tablename__ = "journal_entry_lines"
    __table_args__ = (
        UniqueConstraint(
            "journal_entry_id", "line_no",
            name="uq_journal_entry_lines_entry_line_no",
        ),
        CheckConstraint("line_no > 0", name="ck_journal_entry_lines_line_no_positive"),
        CheckConstraint("debit_amount >= 0", name="ck_journal_entry_lines_debit_non_negative"),
        CheckConstraint("credit_amount >= 0", name="ck_journal_entry_lines_credit_non_negative"),
        CheckConstraint(
            "(debit_amount > 0 AND credit_amount = 0) OR (credit_amount > 0 AND debit_amount = 0)",
            name="ck_journal_entry_lines_one_sided_positive",
        ),
        CheckConstraint(
            "debit_amount = round(debit_amount, 2) AND credit_amount = round(credit_amount, 2)",
            name="ck_journal_entry_lines_scale_2",
        ),
        Index("ix_journal_entry_lines_entry_id", "journal_entry_id"),
        Index("ix_journal_entry_lines_account_id", "account_id"),
        Index("ix_journal_entry_lines_member_id", "member_id"),
        Index("ix_journal_entry_lines_fund_id", "fund_id"),
        Index("ix_journal_entry_lines_project_id", "project_id"),
        Index("ix_journal_entry_lines_bank_account_id", "bank_account_id"),
        Index("ix_journal_entry_lines_account_entry", "account_id", "journal_entry_id"),
        {"schema": "coop"},
    )

    journal_entry_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("coop.journal_entries.id", ondelete="RESTRICT"),
        nullable=False,
    )
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("coop.accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fund_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("coop.members.id", ondelete="RESTRICT"),
        nullable=True,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    debit_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    credit_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Relationships
    journal_entry: Mapped["JournalEntry"] = relationship("JournalEntry", back_populates="lines")
    account: Mapped["Account"] = relationship("Account", back_populates="lines")
    member: Mapped[Optional["Member"]] = relationship("Member", foreign_keys=[member_id])
