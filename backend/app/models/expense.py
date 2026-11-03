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

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.bank_account import BankAccount
    from app.models.fund import Fund
    from app.models.ledger import JournalEntry
    from app.models.project import Project
    from app.models.property import Property
    from app.models.user import User


class Expense(CoopBase):
    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("voucher_number", name="uq_expenses_voucher_number"),
        UniqueConstraint("journal_entry_id", name="uq_expenses_journal_entry_id"),
        CheckConstraint("amount > 0", name="ck_expenses_amount"),
        CheckConstraint("amount = round(amount, 2)", name="ck_expenses_scale_2"),
        CheckConstraint(
            "category IN ('ADMINISTRATIVE', 'MAINTENANCE', 'UTILITIES', 'SALARY', 'TAX', 'LEGAL', 'CONSTRUCTION', 'OTHER')",
            name="ck_expenses_category",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'DISBURSED', 'REJECTED', 'CANCELLED')",
            name="ck_expenses_status",
        ),
        CheckConstraint(
            "approved_by IS NULL OR approved_by <> created_by",
            name="ck_expenses_no_self_approval",
        ),
        Index("ix_expenses_fund_id", "fund_id"),
        Index("ix_expenses_project_id", "project_id"),
        Index("ix_expenses_property_id", "property_id"),
        Index("ix_expenses_category", "category"),
        Index("ix_expenses_status", "status"),
        Index("ix_expenses_date", text("expense_date DESC")),
        Index("ix_expenses_created_by", "created_by"),
        Index("ix_expenses_approved_by", "approved_by"),
        {"schema": "coop"},
    )

    voucher_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    fund_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.funds.id", ondelete="RESTRICT"), nullable=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.projects.id", ondelete="RESTRICT"), nullable=True
    )
    property_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.properties.id", ondelete="RESTRICT"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    vendor: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    receipt_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    receipt_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="DRAFT", server_default=text("'DRAFT'"), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    disbursed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=True
    )
    disbursed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.bank_accounts.id", ondelete="RESTRICT"), nullable=True
    )
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.journal_entries.id", ondelete="RESTRICT"), unique=True, nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    fund: Mapped["Fund | None"] = relationship("Fund")
    project: Mapped["Project | None"] = relationship("Project")
    property: Mapped["Property | None"] = relationship("Property")
    bank_account: Mapped["BankAccount | None"] = relationship("BankAccount")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    submitter: Mapped["User | None"] = relationship("User", foreign_keys=[submitted_by])
    approver: Mapped["User | None"] = relationship("User", foreign_keys=[approved_by])
    disburser: Mapped["User | None"] = relationship("User", foreign_keys=[disbursed_by])
    journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry")
    items: Mapped[list["ExpenseItem"]] = relationship(
        "ExpenseItem", back_populates="expense", cascade="all, delete-orphan"
    )


class ExpenseItem(CoopBase):
    __tablename__ = "expense_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_expense_items_quantity"),
        CheckConstraint("unit_price >= 0", name="ck_expense_items_unit_price"),
        CheckConstraint("total_price >= 0", name="ck_expense_items_total_price"),
        CheckConstraint("unit_price = round(unit_price, 2)", name="ck_expense_items_unit_price_scale_2"),
        CheckConstraint("total_price = round(total_price, 2)", name="ck_expense_items_total_price_scale_2"),
        CheckConstraint("total_price = round(quantity * unit_price, 2)", name="ck_expense_items_math"),
        Index("ix_expense_items_expense_id", "expense_id"),
        {"schema": "coop"},
    )

    expense_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.expenses.id", ondelete="CASCADE"), nullable=False
    )
    item_description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("1.00"), server_default=text("1.00"), nullable=False
    )
    unit_price: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    total_price: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)

    expense: Mapped["Expense"] = relationship("Expense", back_populates="items")
