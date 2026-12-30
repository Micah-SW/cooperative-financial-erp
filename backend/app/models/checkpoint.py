"""
AuditCheckpoint ORM Model.

Entity: AuditCheckpoint
Schema: coop.audit_checkpoints
Module: Core / Audit
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import CoopBase


class AuditCheckpoint(CoopBase):
    """Periodic cryptographic Merkle checkpoint for audit trail verification."""

    __tablename__ = "audit_checkpoints"
    __table_args__ = (
        Index("ix_audit_checkpoints_created_at", "checkpoint_timestamp"),
        {"schema": "coop"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    checkpoint_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=text("now()"),
        nullable=False,
    )
    start_sequence_number: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )
    end_sequence_number: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )
    record_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    chain_head_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    merkle_root_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    signature: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
