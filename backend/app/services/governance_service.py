"""
Board Governance & Resolutions Service.

Manages formal cooperative board meetings, quorum calculations (configured fraction),
meeting minutes, voting resolutions (adopted/rejected), and signatory records.
"""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import log_audit_event
from app.core.enums import AuditAction
from app.core.exceptions import NotFoundException, ValidationError
from app.models.governance import BoardMeeting, BoardResolution
from app.schemas.capability_expansion import (
    BoardMeetingCreate,
    BoardResolutionCreate,
)


class GovernanceService:
    """Service for cooperative governance, board meetings, and resolutions."""

    async def create_meeting(
        self, db: AsyncSession, meeting_in: BoardMeetingCreate, user_id: uuid.UUID
    ) -> BoardMeeting:
        """Create a new board meeting record and calculate quorum."""
        if meeting_in.total_eligible_members <= 0:
            raise ValidationError("total_eligible_members must be positive.")
        if meeting_in.members_present_count < 0:
            raise ValidationError("members_present_count cannot be negative.")
        if meeting_in.members_present_count > meeting_in.total_eligible_members:
            raise ValidationError("members_present_count cannot exceed total_eligible_members.")

        # Check duplicate meeting number
        dup_stmt = select(BoardMeeting).where(BoardMeeting.meeting_number == meeting_in.meeting_number)
        if (await db.execute(dup_stmt)).scalar_one_or_none():
            raise ValidationError(f"Meeting number '{meeting_in.meeting_number}' already exists.")

        from app.services.controls import rules
        policy = await rules(db)
        quorum_pct = (Decimal(str(meeting_in.members_present_count)) / Decimal(str(meeting_in.total_eligible_members))) * Decimal("100.00")
        quorum_pct = Decimal(str(round(quorum_pct, 2)))
        is_quorum_met = (meeting_in.members_present_count * policy.quorum_denominator
                         >= meeting_in.total_eligible_members * policy.quorum_numerator)

        meeting = BoardMeeting(
            id=uuid.uuid4(),
            meeting_number=meeting_in.meeting_number,
            meeting_date=meeting_in.meeting_date,
            meeting_type=meeting_in.meeting_type,
            location=meeting_in.location,
            total_eligible_members=meeting_in.total_eligible_members,
            members_present_count=meeting_in.members_present_count,
            quorum_percentage=quorum_pct,
            is_quorum_met=is_quorum_met,
            agenda=meeting_in.agenda,
            meeting_minutes=meeting_in.meeting_minutes,
            presided_by=meeting_in.presided_by,
            status="DRAFT",
            created_by=user_id,
        )
        db.add(meeting)
        await db.flush()

        await log_audit_event(
            db=db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="BOARD_MEETING",
            entity_id=meeting.id,
            after_state={
                "meeting_number": meeting.meeting_number,
                "quorum_pct": str(meeting.quorum_percentage),
                "is_quorum_met": meeting.is_quorum_met,
            },
        )
        return meeting

    async def get_meeting(self, db: AsyncSession, meeting_id: uuid.UUID) -> BoardMeeting:
        """Retrieve board meeting by ID with resolutions loaded."""
        stmt = (
            select(BoardMeeting)
            .options(selectinload(BoardMeeting.resolutions), selectinload(BoardMeeting.creator))
            .where(BoardMeeting.id == meeting_id)
        )
        meeting = (await db.execute(stmt)).scalar_one_or_none()
        if not meeting:
            raise NotFoundException("Board meeting not found.")
        return meeting

    async def list_meetings(
        self, db: AsyncSession, meeting_type: str | None = None, status: str | None = None
    ) -> list[BoardMeeting]:
        """List board meetings with optional filtering."""
        stmt = (
            select(BoardMeeting)
            .options(selectinload(BoardMeeting.resolutions), selectinload(BoardMeeting.creator))
            .order_by(BoardMeeting.meeting_date.desc())
        )
        if meeting_type:
            stmt = stmt.where(BoardMeeting.meeting_type == meeting_type)
        if status:
            stmt = stmt.where(BoardMeeting.status == status)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def approve_meeting(self, db: AsyncSession, meeting_id: uuid.UUID, user_id: uuid.UUID) -> BoardMeeting:
        """Approve draft meeting minutes."""
        meeting = await self.get_meeting(db, meeting_id)
        if meeting.status != "DRAFT":
            raise ValidationError(f"Cannot approve meeting in status '{meeting.status}'.")

        meeting.status = "APPROVED"
        await db.flush()

        await log_audit_event(
            db=db,
            user_id=user_id,
            action=AuditAction.APPROVE,
            entity_type="BOARD_MEETING",
            entity_id=meeting.id,
            after_state={"status": "APPROVED"},
        )
        return meeting

    async def publish_meeting(self, db: AsyncSession, meeting_id: uuid.UUID, user_id: uuid.UUID) -> BoardMeeting:
        """Publish approved meeting minutes for membership access."""
        meeting = await self.get_meeting(db, meeting_id)
        if meeting.status != "APPROVED":
            raise ValidationError(f"Meeting must be in APPROVED status before publishing. Current: '{meeting.status}'.")

        meeting.status = "PUBLISHED"
        await db.flush()

        await log_audit_event(
            db=db,
            user_id=user_id,
            action=AuditAction.UPDATE,
            entity_type="BOARD_MEETING",
            entity_id=meeting.id,
            after_state={"status": "PUBLISHED"},
        )
        return meeting

    async def create_resolution(
        self, db: AsyncSession, resolution_in: BoardResolutionCreate, user_id: uuid.UUID
    ) -> BoardResolution:
        """Adopt or record a formal board resolution."""
        meeting = await self.get_meeting(db, resolution_in.meeting_id)

        # Strict fail-closed governance: cannot adopt resolutions if meeting quorum was not met
        if not meeting.is_quorum_met:
            raise ValidationError(
                f"Quorum not achieved for meeting '{meeting.meeting_number}' "
                f"({meeting.quorum_percentage}% attendance). Meeting threshold not reached."
            )

        if resolution_in.votes_in_favor + resolution_in.votes_against + resolution_in.votes_abstained > meeting.members_present_count:
            raise ValidationError("Recorded votes cannot exceed meeting attendance.")

        # Check duplicate resolution number
        dup_stmt = select(BoardResolution).where(BoardResolution.resolution_number == resolution_in.resolution_number)
        if (await db.execute(dup_stmt)).scalar_one_or_none():
            raise ValidationError(f"Resolution number '{resolution_in.resolution_number}' already exists.")

        # Determine adoption status based on vote
        if resolution_in.votes_in_favor > resolution_in.votes_against:
            status = "ADOPTED"
        else:
            status = "REJECTED"

        resolution = BoardResolution(
            id=uuid.uuid4(),
            meeting_id=meeting.id,
            resolution_number=resolution_in.resolution_number,
            title=resolution_in.title,
            category=resolution_in.category,
            resolution_text=resolution_in.resolution_text,
            votes_in_favor=resolution_in.votes_in_favor,
            votes_against=resolution_in.votes_against,
            votes_abstained=resolution_in.votes_abstained,
            effective_date=resolution_in.effective_date,
            status=status,
            signatories=resolution_in.signatories or [],
            created_by=user_id,
        )
        db.add(resolution)
        await db.flush()

        await log_audit_event(
            db=db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="BOARD_RESOLUTION",
            entity_id=resolution.id,
            after_state={
                "resolution_number": resolution.resolution_number,
                "category": resolution.category,
                "status": resolution.status,
                "in_favor": resolution.votes_in_favor,
                "against": resolution.votes_against,
            },
        )
        return resolution

    async def get_resolution(self, db: AsyncSession, resolution_id: uuid.UUID) -> BoardResolution:
        """Retrieve resolution by ID."""
        stmt = (
            select(BoardResolution)
            .options(selectinload(BoardResolution.meeting), selectinload(BoardResolution.creator))
            .where(BoardResolution.id == resolution_id)
        )
        res = (await db.execute(stmt)).scalar_one_or_none()
        if not res:
            raise NotFoundException("Board resolution not found.")
        return res

    async def list_resolutions(
        self, db: AsyncSession, category: str | None = None, status: str | None = None
    ) -> list[BoardResolution]:
        """List board resolutions with optional category or status filter."""
        stmt = (
            select(BoardResolution)
            .options(selectinload(BoardResolution.meeting), selectinload(BoardResolution.creator))
            .order_by(BoardResolution.effective_date.desc())
        )
        if category:
            stmt = stmt.where(BoardResolution.category == category)
        if status:
            stmt = stmt.where(BoardResolution.status == status)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def rescind_resolution(
        self, db: AsyncSession, resolution_id: uuid.UUID, user_id: uuid.UUID, reason: str
    ) -> BoardResolution:
        """Rescind an adopted board resolution."""
        res = await self.get_resolution(db, resolution_id)
        if res.status != "ADOPTED":
            raise ValidationError(f"Cannot rescind resolution in status '{res.status}'.")

        res.status = "RESCINDED"
        await db.flush()

        await log_audit_event(
            db=db,
            user_id=user_id,
            action=AuditAction.UPDATE,
            entity_type="BOARD_RESOLUTION",
            entity_id=res.id,
            after_state={"status": "RESCINDED", "reason": reason},
        )
        return res


governance_service = GovernanceService()
