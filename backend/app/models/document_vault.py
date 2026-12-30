import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import synonym, Mapped, mapped_column, relationship

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.user import User


class DocumentVault(CoopBase):
    """Encrypted document vault record storing metadata and storage path."""

    __tablename__ = "document_vault"
    # This table records creation as uploaded_at in the original migration.
    created_at = synonym("uploaded_at")
    __table_args__ = (
        CheckConstraint("file_size_bytes > 0", name="ck_document_vault_size"),
        CheckConstraint(
            "entity_type IN ('BOARD_RESOLUTION', 'MEETING_MINUTES', 'LEASE_AGREEMENT', 'CONTRACTOR_CONTRACT', 'MEMBER_KYC', 'AUDIT_REPORT')",
            name="ck_document_vault_type",
        ),
        Index("ix_document_vault_entity", "entity_type", "entity_id"),
        {"schema": "coop"},
    )

    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    encryption_algorithm: Mapped[str] = mapped_column(
        String(30), default="AES-256-GCM", server_default=text("'AES-256-GCM'"), nullable=False
    )
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    is_confidential: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    uploader: Mapped["User"] = relationship("User", foreign_keys=[uploaded_by])
