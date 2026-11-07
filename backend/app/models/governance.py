import uuid
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.user import User


class BoardMeeting(CoopBase):
    """Board governance meeting record with quorum verification and minutes."""

    __tablename__ = "board_meetings"
    __table_args__ = (
        UniqueConstraint("meeting_number", name="uq_board_meetings_number"),
        CheckConstraint(
            "meeting_type IN ('REGULAR_BOARD', 'EXTRAORDINARY_BOARD', 'ANNUAL_GENERAL_ASSEMBLY')",
            name="ck_board_meetings_type",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'APPROVED', 'PUBLISHED')",
            name="ck_board_meetings_status",
        ),
        {"schema": "coop"},
    )

    meeting_number: Mapped[str] = mapped_column(String(50), nullable=False)
    meeting_date: Mapped[date] = mapped_column(Date, nullable=False)
    meeting_type: Mapped[str] = mapped_column(String(50), nullable=False)
    location: Mapped[str] = mapped_column(
        String(200),
        default="Cooperative Headquarters, Addis Ababa",
        server_default=text("'Cooperative Headquarters, Addis Ababa'"),
        nullable=False,
    )
    total_eligible_members: Mapped[int] = mapped_column(Integer, nullable=False)
    members_present_count: Mapped[int] = mapped_column(Integer, nullable=False)
    quorum_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    is_quorum_met: Mapped[bool] = mapped_column(Boolean, nullable=False)
    agenda: Mapped[str] = mapped_column(Text, nullable=False)
    meeting_minutes: Mapped[str] = mapped_column(Text, nullable=False)
    presided_by: Mapped[str] = mapped_column(String(150), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default="DRAFT", server_default=text("'DRAFT'"), nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    resolutions: Mapped[list["BoardResolution"]] = relationship("BoardResolution", back_populates="meeting")


class BoardResolution(CoopBase):
    """Formal board governance resolution adopted by quorum vote."""

    __tablename__ = "board_resolutions"
    __table_args__ = (
        UniqueConstraint("resolution_number", name="uq_board_resolutions_number"),
        CheckConstraint(
            "category IN ('POLICY_AMENDMENT', 'BUDGET_APPROVAL', 'SETTLEMENT_AUTHORIZATION', 'CAPITAL_PROJECT', 'UBR_RESOLUTION', 'OFFICER_APPOINTMENT')",
            name="ck_board_resolutions_category",
        ),
        CheckConstraint(
            "status IN ('PROPOSED', 'ADOPTED', 'REJECTED', 'RESCINDED')",
            name="ck_board_resolutions_status",
        ),
        CheckConstraint(
            "votes_in_favor >= 0 AND votes_against >= 0 AND votes_abstained >= 0",
            name="ck_board_resolutions_votes",
        ),
        Index("ix_resolutions_category", "category"),
        Index("ix_resolutions_effective", "effective_date"),
        {"schema": "coop"},
    )

    meeting_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.board_meetings.id", ondelete="RESTRICT"), nullable=False
    )
    resolution_number: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    resolution_text: Mapped[str] = mapped_column(Text, nullable=False)
    votes_in_favor: Mapped[int] = mapped_column(Integer, nullable=False)
    votes_against: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    votes_abstained: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default="ADOPTED", server_default=text("'ADOPTED'"), nullable=False
    )
    signatories: Mapped[list[Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )

    meeting: Mapped["BoardMeeting"] = relationship("BoardMeeting", back_populates="resolutions")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
