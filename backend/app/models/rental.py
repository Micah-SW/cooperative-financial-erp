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
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, synonym

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.bank_account import BankAccount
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
    lease_start: Mapped[date] = mapped_column(Date, nullable=False)
    lease_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", server_default=text("'ACTIVE'"), nullable=False)
    terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    rental_unit: Mapped["RentalUnit"] = relationship("RentalUnit", back_populates="leases")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])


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
