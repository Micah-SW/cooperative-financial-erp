"""
Contribution Schedules & Arrears Monitoring API Router.

Provides endpoints for creating monthly contribution schedules (ETB 300 / 50 split)
and computing informational UBR-2 arrears aging matrices without assessing penalties.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.models.contribution_schedule import ContributionSchedule
from app.models.user import User
from app.schemas.capability_expansion import (
    ArrearsSummaryResponse,
    ContributionScheduleResponse,
    MemberArrearsResponse,
    ScheduleGenerateRequest,
)
from app.services.arrears_service import arrears_service

router = APIRouter()


@router.post("/generate", response_model=list[ContributionScheduleResponse], status_code=status.HTTP_201_CREATED)
async def generate_schedules(
    payload: ScheduleGenerateRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> list[ContributionScheduleResponse]:
    """Generate 12 monthly contribution cycles for the specified fiscal year."""
    schedules = await arrears_service.generate_fiscal_year_schedules(
        db, fiscal_year=payload.fiscal_year, created_by=current_user.id
    )
    await db.commit()
    return [ContributionScheduleResponse.model_validate(s) for s in schedules]


@router.get("", response_model=list[ContributionScheduleResponse])
async def list_schedules(
    fiscal_year: int | None = Query(default=None),
    is_active: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ContributionScheduleResponse]:
    """List contribution schedules ordered by due date."""
    stmt = select(ContributionSchedule).where(ContributionSchedule.is_active == is_active)
    if fiscal_year:
        stmt = stmt.where(ContributionSchedule.fiscal_year == fiscal_year)
    stmt = stmt.order_by(ContributionSchedule.due_date.asc())
    schedules = (await db.execute(stmt)).scalars().all()
    return [ContributionScheduleResponse.model_validate(s) for s in schedules]


@router.get("/arrears", response_model=ArrearsSummaryResponse)
async def get_arrears_summary(
    as_of_date: date | None = Query(default=None),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> ArrearsSummaryResponse:
    """
    Generate cooperative-wide arrears aging matrix.
    STRICT UBR-2 QUARANTINE: Informational only; zero penalties or interest assessed.
    """
    return await arrears_service.calculate_all_members_arrears_summary(db, as_of_date=as_of_date)


@router.get("/arrears/member/{member_id}", response_model=MemberArrearsResponse)
async def get_member_arrears(
    member_id: uuid.UUID,
    as_of_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemberArrearsResponse:
    """Calculate specific member's arrears aging breakdown."""
    return await arrears_service.calculate_member_arrears(db, member_id, as_of_date=as_of_date)
