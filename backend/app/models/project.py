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
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import ProjectStatus
from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.expense import Expense
    from app.models.fund import Fund
    from app.models.user import User


class Project(CoopBase):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PLANNING', 'UNDER_CONSTRUCTION', 'OPERATIONAL', 'COMPLETED', 'SUSPENDED')",
            name="ck_projects_status",
        ),
        CheckConstraint("budget >= 0", name="ck_projects_budget"),
        CheckConstraint("budget = round(budget, 2)", name="ck_projects_budget_scale_2"),
        CheckConstraint("spent >= 0", name="ck_projects_spent"),
        CheckConstraint("spent = round(spent, 2)", name="ck_projects_spent_scale_2"),
        CheckConstraint(
            "target_completion_date IS NULL OR target_completion_date >= start_date",
            name="ck_projects_dates",
        ),
        Index("ix_projects_status", "status"),
        Index("ix_projects_fund_id", "fund_id"),
        {"schema": "coop"},
    )

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default=ProjectStatus.PLANNING.value, server_default=text("'PLANNING'"), nullable=False
    )
    fund_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.funds.id", ondelete="RESTRICT"), nullable=True
    )
    budget: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    spent: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    target_completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    fund: Mapped["Fund | None"] = relationship("Fund")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    phases: Mapped[list["ProjectPhase"]] = relationship("ProjectPhase", back_populates="project")
    contracts: Mapped[list["ContractorContract"]] = relationship("ContractorContract", back_populates="project")


class ProjectPhase(CoopBase):
    """Construction project phase with dedicated budget and tracking."""

    __tablename__ = "project_phases"
    __table_args__ = (
        UniqueConstraint("project_id", "phase_number", name="uq_project_phases_order"),
        CheckConstraint("budget >= 0 AND budget = round(budget, 2)", name="ck_project_phases_budget"),
        CheckConstraint("spent >= 0 AND spent = round(spent, 2)", name="ck_project_phases_spent"),
        CheckConstraint(
            "status IN ('NOT_STARTED', 'IN_PROGRESS', 'COMPLETED', 'SUSPENDED')",
            name="ck_project_phases_status",
        ),
        {"schema": "coop"},
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.projects.id", ondelete="RESTRICT"), nullable=False
    )
    phase_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    budget: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    spent: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    target_completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    actual_completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="NOT_STARTED", server_default=text("'NOT_STARTED'"), nullable=False
    )

    project: Mapped["Project"] = relationship("Project", back_populates="phases")
    contracts: Mapped[list["ContractorContract"]] = relationship("ContractorContract", back_populates="phase")


class ContractorContract(CoopBase):
    """Contractor agreement for capital project construction scope and retentions."""

    __tablename__ = "contractor_contracts"
    __table_args__ = (
        UniqueConstraint("contract_number", name="uq_contractor_contracts_number"),
        CheckConstraint("total_contract_value > 0", name="ck_contractor_contracts_value"),
        CheckConstraint("retention_pct >= 0 AND retention_pct <= 20", name="ck_contractor_contracts_retention"),
        CheckConstraint("status IN ('ACTIVE', 'COMPLETED', 'TERMINATED')", name="ck_contractor_contracts_status"),
        {"schema": "coop"},
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.projects.id", ondelete="RESTRICT"), nullable=False
    )
    phase_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.project_phases.id", ondelete="RESTRICT"), nullable=True
    )
    contract_number: Mapped[str] = mapped_column(String(50), nullable=False)
    contractor_name: Mapped[str] = mapped_column(String(150), nullable=False)
    contractor_tin: Mapped[str] = mapped_column(String(50), nullable=False)
    contractor_phone: Mapped[str] = mapped_column(String(50), nullable=False)
    scope_of_work: Mapped[str] = mapped_column(Text, nullable=False)
    total_contract_value: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    retention_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("5.00"), server_default=text("5.00"), nullable=False
    )
    signed_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default="ACTIVE", server_default=text("'ACTIVE'"), nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    project: Mapped["Project"] = relationship("Project", back_populates="contracts")
    phase: Mapped["ProjectPhase | None"] = relationship("ProjectPhase", back_populates="contracts")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    milestones: Mapped[list["ProjectMilestone"]] = relationship("ProjectMilestone", back_populates="contract")
    retentions: Mapped[list["ContractorRetention"]] = relationship("ContractorRetention", back_populates="contract")


class ProjectMilestone(CoopBase):
    """Certified progress milestone with retention withholding and net payment."""

    __tablename__ = "project_milestones"
    __table_args__ = (
        UniqueConstraint("contract_id", "milestone_number", name="uq_contract_milestones_order"),
        CheckConstraint("gross_amount > 0", name="ck_milestones_gross_pos"),
        CheckConstraint("retention_amount >= 0", name="ck_milestones_retention_pos"),
        CheckConstraint("net_payable_amount > 0", name="ck_milestones_net_pos"),
        CheckConstraint("net_payable_amount = (gross_amount - retention_amount)", name="ck_milestones_math"),
        CheckConstraint(
            "status IN ('PENDING', 'CERTIFIED', 'APPROVED', 'DISBURSED')",
            name="ck_milestones_status",
        ),
        {"schema": "coop"},
    )

    contract_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.contractor_contracts.id", ondelete="RESTRICT"), nullable=False
    )
    milestone_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    deliverable_description: Mapped[str] = mapped_column(Text, nullable=False)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    retention_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    net_payable_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    engineer_certificate_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="PENDING", server_default=text("'PENDING'"), nullable=False
    )
    certified_by: Mapped[str | None] = mapped_column(String(150), nullable=True)
    certified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=True
    )
    expense_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.expenses.id", ondelete="RESTRICT"), nullable=True
    )

    contract: Mapped["ContractorContract"] = relationship("ContractorContract", back_populates="milestones")
    approver: Mapped["User | None"] = relationship("User", foreign_keys=[approved_by])
    expense: Mapped["Expense | None"] = relationship("Expense")
    retention: Mapped["ContractorRetention | None"] = relationship("ContractorRetention", back_populates="milestone", uselist=False)


class ContractorRetention(CoopBase):
    """Contractor retention funds withheld in escrow until defect liability expiry."""

    __tablename__ = "contractor_retentions"
    __table_args__ = (
        CheckConstraint("retention_amount > 0", name="ck_retentions_amount_pos"),
        CheckConstraint("status IN ('HELD', 'RELEASED', 'FORFEITED')", name="ck_retentions_status"),
        {"schema": "coop"},
    )

    contract_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.contractor_contracts.id", ondelete="RESTRICT"), nullable=False
    )
    milestone_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.project_milestones.id", ondelete="RESTRICT"), nullable=False
    )
    retention_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    defect_liability_period_months: Mapped[int] = mapped_column(
        Integer, default=12, server_default=text("12"), nullable=False
    )
    release_due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default="HELD", server_default=text("'HELD'"), nullable=False
    )
    release_expense_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.expenses.id", ondelete="RESTRICT"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    contract: Mapped["ContractorContract"] = relationship("ContractorContract", back_populates="retentions")
    milestone: Mapped["ProjectMilestone"] = relationship("ProjectMilestone", back_populates="retention")
    release_expense: Mapped["Expense | None"] = relationship("Expense")

