import uuid
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.bank_account import BankAccount
    from app.models.bank_statement_line import BankStatementLine
    from app.models.user import User


class BankStatementBatch(CoopBase):
    """Uploaded bank statement file batch tracking ingestion and matching status."""

    __tablename__ = "bank_statement_batches"
    __table_args__ = (
        UniqueConstraint("bank_account_id", "file_hash", name="uq_bank_batches_hash"),
        CheckConstraint(
            "file_format IN ('CSV', 'XLSX', 'MT940', 'CAMT053')",
            name="ck_bank_batches_format",
        ),
        CheckConstraint(
            "status IN ('UPLOADED', 'PARSED', 'MATCHING', 'RECONCILED')",
            name="ck_bank_batches_status",
        ),
        {"schema": "coop"},
    )

    bank_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.bank_accounts.id", ondelete="RESTRICT"), nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_format: Mapped[str] = mapped_column(String(20), nullable=False)
    statement_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    statement_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    closing_balance: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    total_lines: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    matched_lines: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    suspense_lines: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default="UPLOADED", server_default=text("'UPLOADED'"), nullable=False
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    bank_account: Mapped["BankAccount"] = relationship("BankAccount")
    uploader: Mapped["User"] = relationship("User", foreign_keys=[uploaded_by])
    lines: Mapped[list["BankStatementLine"]] = relationship("BankStatementLine", back_populates="batch")


class BankStatementSplit(CoopBase):
    """Split allocation of a single lump-sum bank deposit across entities/periods."""

    __tablename__ = "bank_statement_splits"
    __table_args__ = (
        UniqueConstraint("statement_line_id", "split_index", name="uq_bank_splits_line_idx"),
        CheckConstraint("amount > 0 AND amount = round(amount, 2)", name="ck_bank_splits_amount"),
        CheckConstraint(
            "target_type IN ('MEMBER_CONTRIBUTION', 'COMMERCIAL_RENT', 'OPERATING_INCOME', 'SUSPENSE_REMAINDER')",
            name="ck_bank_splits_type",
        ),
        {"schema": "coop"},
    )

    statement_line_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.bank_statement_lines.id", ondelete="RESTRICT"), nullable=False
    )
    split_index: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    target_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    period_label: Mapped[str | None] = mapped_column(String(50), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    statement_line: Mapped["BankStatementLine"] = relationship("BankStatementLine", back_populates="splits")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
