import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, require_role
from app.core.enums import UserRole
from app.models.user import User
from app.services.report_service import report_service

router = APIRouter()

REPORT_ROLES = (
    UserRole.ADMIN,
    UserRole.OFFICER,
    UserRole.AUDITOR,
    UserRole.TREASURER,
    UserRole.CASHIER,
)


@router.get("/member-compliance")
async def get_member_compliance(
    current_user: User = Depends(require_role(*REPORT_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await report_service.member_compliance(db)


@router.get("/trial-balance")
async def get_trial_balance(
    as_of_date: date | None = Query(default=None),
    current_user: User = Depends(require_role(*REPORT_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await report_service.trial_balance(db, as_of_date=as_of_date)


@router.get("/income-statement")
async def get_income_statement(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(require_role(*REPORT_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await report_service.income_statement(db, start_date=start_date, end_date=end_date)


@router.get("/member/{id}/statement")
async def get_member_statement_report(
    id: uuid.UUID,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    current_user: User = Depends(require_role(*REPORT_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await report_service.member_statement(db, member_id=id, from_date=from_date, to_date=to_date)
