"""
Break-Glass Emergency Recovery and Trustee ORM Models.

Entities:
    - Trustee (coop.trustees)
    - BreakGlassIncident (coop.break_glass_incidents)
    - BreakGlassApproval (coop.break_glass_approvals)
    - UserRecoveryCode (coop.user_recovery_codes)
"""

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.user import User


class Trustee(CoopBase):
    """Registered cooperative trustee authorized for break-glass emergency recovery."""

    __tablename__ = "trustees"
    __table_args__ = (
        UniqueConstraint("email", name="uq_trustees_email"),
        {"schema": "coop"},
    )

    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    role_title: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    public_key_or_token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False,
    )

    # Relationships
    approvals: Mapped[list["BreakGlassApproval"]] = relationship(
        "BreakGlassApproval",
        back_populates="trustee",
    )


class BreakGlassIncident(CoopBase):
    """Break-glass emergency recovery incident tracking 2-person authorization."""

    __tablename__ = "break_glass_incidents"
    __table_args__ = (
        UniqueConstraint("incident_number", name="uq_break_glass_incident_number"),
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'EXECUTED', 'EXPIRED', 'REJECTED')",
            name="ck_break_glass_status",
        ),
        Index("ix_break_glass_status", "status"),
        {"schema": "coop"},
    )

    incident_number: Mapped[str] = mapped_column(String(50), nullable=False)
    target_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("coop.users.id"),
        nullable=True,
    )
    initiator_name: Mapped[str] = mapped_column(String(100), nullable=False)
    initiator_email: Mapped[str] = mapped_column(String(255), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    challenge_nonce: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30),
        default="PENDING",
        server_default=text("'PENDING'"),
        nullable=False,
    )
    approvals_required: Mapped[int] = mapped_column(
        Integer,
        default=2,
        server_default=text("2"),
        nullable=False,
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    executed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_by_ip: Mapped[str | None] = mapped_column(
        String(45),
        nullable=True,
    )

    # Relationships
    target_user: Mapped["User | None"] = relationship("User")
    approvals: Mapped[list["BreakGlassApproval"]] = relationship(
        "BreakGlassApproval",
        back_populates="incident",
        cascade="all, delete-orphan",
    )


class BreakGlassApproval(CoopBase):
    """Individual trustee cryptographic approval for a break-glass incident."""

    __tablename__ = "break_glass_approvals"
    __table_args__ = (
        UniqueConstraint("incident_id", "trustee_id", name="uq_break_glass_incident_trustee"),
        {"schema": "coop"},
    )

    incident_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("coop.break_glass_incidents.id"),
        nullable=False,
    )
    trustee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("coop.trustees.id"),
        nullable=False,
    )
    signature: Mapped[str] = mapped_column(String(255), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=text("now()"),
        nullable=False,
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Relationships
    incident: Mapped["BreakGlassIncident"] = relationship(
        "BreakGlassIncident",
        back_populates="approvals",
    )
    trustee: Mapped["Trustee"] = relationship(
        "Trustee",
        back_populates="approvals",
    )


class UserRecoveryCode(CoopBase):
    """Single-use hashed recovery code for MFA bypass / credential recovery."""

    __tablename__ = "user_recovery_codes"
    __table_args__ = (
        Index("ix_user_recovery_codes_user_id", "user_id"),
        {"schema": "coop"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("coop.users.id"),
        nullable=False,
    )
    code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_used: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="recovery_codes")
