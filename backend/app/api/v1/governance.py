"""
Board Governance Meetings & Resolutions API Router.

Manages board governance meetings, quorum verification (present/eligible >= 67%),
meeting minutes approval and publishing, and resolution voting records.
"""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.core.exceptions import AuthorizationError
from app.models.governance import BoardMeeting
from sqlalchemy import select
from app.models.user import User
from app.schemas.capability_expansion import (
    BoardMeetingCreate,
    BoardMeetingResponse,
    BoardResolutionCreate,
    BoardResolutionResponse,
)
from app.services.governance_service import governance_service

router = APIRouter()


def public_only(user: User) -> bool:
    return user.role not in (UserRole.ADMIN, UserRole.TREASURER, UserRole.OFFICER, UserRole.AUDITOR)


@router.post("/meetings", response_model=BoardMeetingResponse, status_code=status.HTTP_201_CREATED)
async def create_meeting(
    payload: BoardMeetingCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER)),
    db: AsyncSession = Depends(get_db),
) -> BoardMeetingResponse:
    """Create a new board meeting record and verify quorum."""
    meeting = await governance_service.create_meeting(db, payload, current_user.id)
    await db.commit()
    return BoardMeetingResponse.model_validate(meeting)


@router.get("/meetings", response_model=list[BoardMeetingResponse])
async def list_meetings(
    meeting_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[BoardMeetingResponse]:
    """List board governance meetings."""
    meetings = await governance_service.list_meetings(db, meeting_type=meeting_type, status=status_filter)
    if public_only(current_user):
        meetings = [m for m in meetings if m.status == "PUBLISHED"]
    return [BoardMeetingResponse.model_validate(m) for m in meetings]


@router.get("/meetings/{meeting_id}", response_model=BoardMeetingResponse)
async def get_meeting(
    meeting_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BoardMeetingResponse:
    """Retrieve details of a board meeting with adopted resolutions."""
    meeting = await governance_service.get_meeting(db, meeting_id)
    if public_only(current_user) and meeting.status != "PUBLISHED":
        raise AuthorizationError("Only published minutes are available.")
    return BoardMeetingResponse.model_validate(meeting)


@router.post("/meetings/{meeting_id}/approve", response_model=BoardMeetingResponse)
async def approve_meeting(
    meeting_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> BoardMeetingResponse:
    """Approve meeting minutes."""
    meeting = await governance_service.approve_meeting(db, meeting_id, current_user.id)
    await db.commit()
    return BoardMeetingResponse.model_validate(meeting)


@router.post("/meetings/{meeting_id}/publish", response_model=BoardMeetingResponse)
async def publish_meeting(
    meeting_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> BoardMeetingResponse:
    """Publish meeting minutes for cooperative membership access."""
    meeting = await governance_service.publish_meeting(db, meeting_id, current_user.id)
    await db.commit()
    return BoardMeetingResponse.model_validate(meeting)


@router.post("/resolutions", response_model=BoardResolutionResponse, status_code=status.HTTP_201_CREATED)
async def create_resolution(
    payload: BoardResolutionCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER)),
    db: AsyncSession = Depends(get_db),
) -> BoardResolutionResponse:
    """Adopt and record a formal board resolution."""
    resolution = await governance_service.create_resolution(db, payload, current_user.id)
    await db.commit()
    return BoardResolutionResponse.model_validate(resolution)


@router.get("/resolutions", response_model=list[BoardResolutionResponse])
async def list_resolutions(
    category: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[BoardResolutionResponse]:
    """List board resolutions."""
    resolutions = await governance_service.list_resolutions(db, category=category, status=status_filter)
    if public_only(current_user):
        published = set(await db.scalars(select(BoardMeeting.id).where(BoardMeeting.status == "PUBLISHED")))
        resolutions = [r for r in resolutions if r.meeting_id in published]
    return [BoardResolutionResponse.model_validate(r) for r in resolutions]


@router.get("/resolutions/{resolution_id}", response_model=BoardResolutionResponse)
async def get_resolution(
    resolution_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BoardResolutionResponse:
    """Retrieve details of a board resolution."""
    resolution = await governance_service.get_resolution(db, resolution_id)
    if public_only(current_user) and await db.scalar(select(BoardMeeting.status).where(
        BoardMeeting.id == resolution.meeting_id
    )) != "PUBLISHED":
        raise AuthorizationError("Only published resolutions are available.")
    return BoardResolutionResponse.model_validate(resolution)


@router.post("/resolutions/{resolution_id}/rescind", response_model=BoardResolutionResponse)
async def rescind_resolution(
    resolution_id: uuid.UUID,
    reason: str = Query(..., min_length=2),
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> BoardResolutionResponse:
    """Rescind an adopted board resolution."""
    resolution = await governance_service.rescind_resolution(db, resolution_id, current_user.id, reason=reason)
    await db.commit()
    return BoardResolutionResponse.model_validate(resolution)
