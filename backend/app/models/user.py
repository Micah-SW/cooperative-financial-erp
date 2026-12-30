"""
User ORM Model.

Entity: User
Schema: coop.users
Module: Core

See: docs/archive/specifications/database-schema.md → coop.users
See: docs/archive/specifications/domain-model.md → User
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

from app.core.enums import UserRole
from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.audit_log import AuditLog
    from app.models.break_glass import UserRecoveryCode
    from app.models.member import Member
    from app.models.system_config import SystemConfig


class User(CoopBase):
    """User account model for system access."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("username", name="uq_users_username"),
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint(
            "role IN ('ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'MEMBER', 'TREASURER', 'VIEWER')",
            name="ck_users_role",
        ),
        Index("ix_users_role", "role"),
        Index(
            "uq_users_member_id",
            "member_id",
            unique=True,
            postgresql_where=text("member_id IS NOT NULL"),
            sqlite_where=text("member_id IS NOT NULL"),
        ),
        {"schema": "coop"},
    )

    username: Mapped[str] = mapped_column(String(50), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[UserRole] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False,
    )
    last_login: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_secret: Mapped[str | None] = mapped_column(
        String(256),
        nullable=True,
    )
    is_mfa_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )
    mfa_enrolled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    password_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=text("now()"),
        nullable=False,
    )
    failed_login_attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("coop.members.id", ondelete="RESTRICT", use_alter=True),
        nullable=True,
    )

    # Relationships
    member: Mapped["Member | None"] = relationship(
        "Member",
        foreign_keys=[member_id],
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="user",
        passive_deletes=True,
    )
    created_configs: Mapped[list["SystemConfig"]] = relationship(
        "SystemConfig",
        back_populates="creator",
    )
    recovery_codes: Mapped[list["UserRecoveryCode"]] = relationship(
        "UserRecoveryCode",
        back_populates="user",
        cascade="all, delete-orphan",
    )
