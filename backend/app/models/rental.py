import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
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
    from app.models.expense import Expense
    from app.models.ledger import JournalEntry
    from app.models.property import Property
    from app.models.user import User


class RentalUnit(CoopBase):
    __tablename__ = "rental_units"
    __table_args__ = (
        UniqueConstraint("property_id", "unit_number", name="uq_rental_units_property_unit"),
        CheckConstraint("monthly_rent >= 0", name="ck_rental_units_monthly_rent"),
        CheckConstraint("monthly_rent = round(monthly_rent, 2)", name="ck_rental_units_monthly_rent_scale_2"),
        CheckConstraint(
            "lease_end IS NULL OR lease_start IS NULL OR lease_end >= lease_start",
            name="ck_rental_units_lease_dates",
        ),
        Index("ix_rental_units_property_id", "property_id"),
        Index("ix_rental_units_is_occupied", "is_occupied"),
        {"schema": "coop"},
    )

    property_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.properties.id", ondelete="RESTRICT"), nullable=False
    )
    unit_number: Mapped[str] = mapped_column(String(50), nullable=False)
    unit_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    floor_area_sqm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    monthly_rent: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    is_occupied: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    tenant_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tenant_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tenant_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    lease_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    lease_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    property: Mapped["Property"] = relationship("Property", back_populates="units")
    leases: Mapped[list["Lease"]] = relationship("Lease", back_populates="rental_unit")

    unit_identifier = synonym("unit_number")


class Lease(CoopBase):
    __tablename__ = "leases"
    __table_args__ = (
        CheckConstraint("monthly_rent >= 0", name="ck_leases_monthly_rent"),
        CheckConstraint("monthly_rent = round(monthly_rent, 2)", name="ck_leases_monthly_rent_scale_2"),
        CheckConstraint("deposit_amount >= 0", name="ck_leases_deposit"),
        CheckConstraint("deposit_amount = round(deposit_amount, 2)", name="ck_leases_deposit_scale_2"),
        CheckConstraint("status IN ('ACTIVE', 'TERMINATED', 'EXPIRED')", name="ck_leases_status"),
        CheckConstraint("lease_end IS NULL OR lease_end >= lease_start", name="ck_leases_dates"),
        Index("ix_leases_rental_unit_id", "rental_unit_id"),
        Index("ix_leases_status", "status"),
        Index("ix_leases_tenant_name", "tenant_name"),
        {"schema": "coop"},
    )

    lease_number: Mapped[str] = mapped_column(
        String(50), default="LSE-0000", server_default=text("'LSE-0000'"), nullable=False
    )
    rental_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.rental_units.id", ondelete="RESTRICT"), nullable=False
    )
    tenant_name: Mapped[str] = mapped_column(String(100), nullable=False)
    tenant_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    tenant_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    monthly_rent: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    deposit_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    annual_escalation_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    next_escalation_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    security_deposit_status: Mapped[str] = mapped_column(
        String(30), default="NOT_PAID", server_default=text("'NOT_PAID'"), nullable=False
    )
    security_deposit_journal_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.journal_entries.id", ondelete="RESTRICT"), nullable=True
    )
    lease_start: Mapped[date] = mapped_column(Date, nullable=False)
    lease_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", server_default=text("'ACTIVE'"), nullable=False)
    terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    rental_unit: Mapped["RentalUnit"] = relationship("RentalUnit", back_populates="leases")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    security_deposit_journal: Mapped["JournalEntry | None"] = relationship(
        "JournalEntry", foreign_keys=[security_deposit_journal_id]
    )
    invoices: Mapped[list["RentInvoice"]] = relationship("RentInvoice", back_populates="lease")


class RentalIncome(CoopBase):
    __tablename__ = "rental_income"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_rental_income_amount"),
        CheckConstraint("amount = round(amount, 2)", name="ck_rental_income_scale_2"),
        Index("ix_rental_income_property_id", "property_id"),
        Index("ix_rental_income_unit_id", "rental_unit_id"),
        Index("ix_rental_income_date", text("payment_date DESC")),
        Index("ix_rental_income_bank_ref", "bank_reference"),
        {"schema": "coop"},
    )

    property_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.properties.id", ondelete="RESTRICT"), nullable=False
    )
    rental_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.rental_units.id", ondelete="RESTRICT"), nullable=False
    )
    lease_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.leases.id", ondelete="RESTRICT"), nullable=True
    )
    tenant_name: Mapped[str] = mapped_column(String(100), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(50), default="BANK_DEPOSIT", server_default=text("'BANK_DEPOSIT'"), nullable=False)
    bank_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.bank_accounts.id", ondelete="RESTRICT"), nullable=True
    )
    period_label: Mapped[str | None] = mapped_column(String(50), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.journal_entries.id", ondelete="RESTRICT"), unique=True, nullable=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    property: Mapped["Property"] = relationship("Property")
    rental_unit: Mapped["RentalUnit"] = relationship("RentalUnit")
    lease: Mapped["Lease | None"] = relationship("Lease")
    bank_account: Mapped["BankAccount | None"] = relationship("BankAccount")
    journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])

    unit_id = synonym("rental_unit_id")


class RentInvoice(CoopBase):
    """Monthly commercial rental invoice issued to tenant."""

    __tablename__ = "rent_invoices"
    __table_args__ = (
        UniqueConstraint("invoice_number", name="uq_rent_invoices_number"),
        CheckConstraint("rent_amount > 0 AND rent_amount = round(rent_amount, 2)", name="ck_rent_invoices_amount"),
        CheckConstraint("paid_amount >= 0 AND paid_amount <= rent_amount", name="ck_rent_invoices_paid_bounds"),
        CheckConstraint(
            "status IN ('ISSUED', 'PARTIALLY_PAID', 'PAID', 'OVERDUE', 'CANCELLED')",
            name="ck_rent_invoices_status",
        ),
        Index("ix_rent_invoices_lease", "lease_id"),
        Index("ix_rent_invoices_status", "status"),
        {"schema": "coop"},
    )

    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False)
    lease_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.leases.id", ondelete="RESTRICT"), nullable=False
    )
    rental_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.rental_units.id", ondelete="RESTRICT"), nullable=False
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.properties.id", ondelete="RESTRICT"), nullable=False
    )
    period_label: Mapped[str] = mapped_column(String(50), nullable=False)
    rent_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default="ISSUED", server_default=text("'ISSUED'"), nullable=False
    )
    paid_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    lease: Mapped["Lease"] = relationship("Lease", back_populates="invoices")
    rental_unit: Mapped["RentalUnit"] = relationship("RentalUnit")
    property: Mapped["Property"] = relationship("Property")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])


class MaintenanceWorkOrder(CoopBase):
    """Property maintenance work order tracked through completion and expense posting."""

    __tablename__ = "maintenance_work_orders"
    __table_args__ = (
        UniqueConstraint("work_order_number", name="uq_work_orders_number"),
        CheckConstraint(
            "category IN ('PLUMBING', 'ELECTRICAL', 'STRUCTURAL', 'HVAC', 'PAINTING', 'CLEANING', 'OTHER')",
            name="ck_work_orders_category",
        ),
        CheckConstraint("priority IN ('LOW', 'MEDIUM', 'HIGH', 'EMERGENCY')", name="ck_work_orders_priority"),
        CheckConstraint(
            "status IN ('REPORTED', 'APPROVED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')",
            name="ck_work_orders_status",
        ),
        CheckConstraint("estimated_cost >= 0", name="ck_work_orders_est_cost"),
        CheckConstraint("actual_cost >= 0", name="ck_work_orders_act_cost"),
        Index("ix_work_orders_property", "property_id"),
        Index("ix_work_orders_status", "status"),
        {"schema": "coop"},
    )

    work_order_number: Mapped[str] = mapped_column(String(50), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.properties.id", ondelete="RESTRICT"), nullable=False
    )
    rental_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.rental_units.id", ondelete="RESTRICT"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    priority: Mapped[str] = mapped_column(
        String(20), default="MEDIUM", server_default=text("'MEDIUM'"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(30), default="REPORTED", server_default=text("'REPORTED'"), nullable=False
    )
    estimated_cost: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    actual_cost: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    contractor_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    contractor_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    expense_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.expenses.id", ondelete="RESTRICT"), nullable=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    property: Mapped["Property"] = relationship("Property")
    rental_unit: Mapped["RentalUnit | None"] = relationship("RentalUnit")
    expense: Mapped["Expense | None"] = relationship("Expense")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    approver: Mapped["User | None"] = relationship("User", foreign_keys=[approved_by])

