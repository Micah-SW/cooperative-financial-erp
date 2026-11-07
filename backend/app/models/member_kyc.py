import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.member import Member
    from app.models.user import User


class MemberKYC(CoopBase):
    """Member KYC verification details and payout bank info."""

    __tablename__ = "member_kyc"
    __table_args__ = (
        UniqueConstraint("member_id", name="uq_member_kyc_member"),
        CheckConstraint(
            "id_type IN ('NATIONAL_ID', 'KEBELE_ID', 'PASSPORT', 'DRIVERS_LICENSE')",
            name="ck_member_kyc_id_type",
        ),
        CheckConstraint(
            "verification_status IN ('PENDING', 'VERIFIED', 'REJECTED')",
            name="ck_member_kyc_status",
        ),
        Index("ix_member_kyc_status", "verification_status"),
        {"schema": "coop"},
    )

    member_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.members.id", ondelete="RESTRICT"), nullable=False
    )
    id_type: Mapped[str] = mapped_column(String(50), nullable=False)
    id_number: Mapped[str] = mapped_column(String(100), nullable=False)
    id_issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    id_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    id_document_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    emergency_contact_name: Mapped[str] = mapped_column(String(150), nullable=False)
    emergency_contact_phone: Mapped[str] = mapped_column(String(50), nullable=False)
    emergency_contact_relationship: Mapped[str] = mapped_column(String(50), nullable=False)
    payout_bank_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    payout_account_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    payout_account_holder: Mapped[str | None] = mapped_column(String(150), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(30),
        default="PENDING",
        server_default=text("'PENDING'"),
        nullable=False,
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    member: Mapped["Member"] = relationship("Member", back_populates="kyc")
    verifier: Mapped["User | None"] = relationship("User", foreign_keys=[verified_by])
