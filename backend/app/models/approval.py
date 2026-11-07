import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.user import User


class ApprovalPolicy(CoopBase):
    """Tiered approval policy defining monetary thresholds and maker-checker rules."""

    __tablename__ = "approval_policies"
    __table_args__ = (
        CheckConstraint(
            "transaction_category IN ('EXPENSE', 'SETTLEMENT', 'FUND_TRANSFER', 'CONTRACT_MILESTONE')",
            name="ck_approval_policies_category",
        ),
        {"schema": "coop"},
    )

    transaction_category: Mapped[str] = mapped_column(String(50), nullable=False)
    min_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    max_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    required_role_level_1: Mapped[str] = mapped_column(String(20), nullable=False)
    required_role_level_2: Mapped[str | None] = mapped_column(String(20), nullable=True)
    requires_dual_approval: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])


class ApprovalRequest(CoopBase):
    """Maker-checker authorization request with multi-level approval history."""

    __tablename__ = "approval_requests"
    __table_args__ = (
        CheckConstraint(
            "current_status IN ('PENDING_L1', 'PENDING_L2', 'APPROVED', 'REJECTED', 'CANCELLED')",
            name="ck_approval_requests_status",
        ),
        CheckConstraint(
            "l1_approver_id IS NULL OR l1_approver_id <> created_by",
            name="ck_approval_no_self_l1",
        ),
        CheckConstraint(
            "l2_approver_id IS NULL OR l2_approver_id <> created_by",
            name="ck_approval_no_self_l2",
        ),
        CheckConstraint(
            "l2_approver_id IS NULL OR l2_approver_id <> l1_approver_id",
            name="ck_approval_distinct_approvers",
        ),
        Index("ix_approval_requests_entity", "entity_type", "entity_id"),
        Index("ix_approval_requests_status", "current_status"),
        {"schema": "coop"},
    )

    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.approval_policies.id", ondelete="RESTRICT"), nullable=False
    )
    current_status: Mapped[str] = mapped_column(
        String(30), default="PENDING_L1", server_default=text("'PENDING_L1'"), nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )
    l1_approver_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=True
    )
    l1_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    l1_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    l2_approver_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=True
    )
    l2_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    l2_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    policy: Mapped["ApprovalPolicy"] = relationship("ApprovalPolicy")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    l1_approver: Mapped["User | None"] = relationship("User", foreign_keys=[l1_approver_id])
    l2_approver: Mapped["User | None"] = relationship("User", foreign_keys=[l2_approver_id])
