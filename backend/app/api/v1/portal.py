"""
Member Self-Service Portal API Router.

Provides authenticated endpoints for cooperative members to view their profile,
submit and update KYC details, access the cryptographically sealed passbook,
and view personal financial statements.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.models.user import User
from app.schemas.capability_expansion import (
    KYCResponse,
    KYCSubmitRequest,
    KYCVerifyRequest,
    MemberPassbookResponse,
    MemberPortalProfileResponse,
)
from app.services.portal_service import portal_service
from app.services.report_service import ReportService

router = APIRouter()
report_service = ReportService()


@router.get("/me", response_model=MemberPortalProfileResponse)
async def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemberPortalProfileResponse:
    """Retrieve logged-in member's profile, KYC status, share count, and total holdings."""
    return await portal_service.get_member_profile(db, current_user.id)


@router.put("/kyc", response_model=KYCResponse)
async def submit_or_update_kyc(
    payload: KYCSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> KYCResponse:
    """Submit or update personal KYC contact, identification, and payout bank information."""
    kyc = await portal_service.submit_or_update_kyc(db, current_user.id, payload)
    await db.commit()
    return KYCResponse.model_validate(kyc)


@router.post("/kyc/{member_id}/verify", response_model=KYCResponse)
async def verify_member_kyc(
    member_id: uuid.UUID,
    payload: KYCVerifyRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER)),
    db: AsyncSession = Depends(get_db),
) -> KYCResponse:
    """Administrative approval or rejection of submitted member KYC documentation."""
    kyc = await portal_service.verify_kyc(
        db,
        member_id=member_id,
        verifier_id=current_user.id,
        status=payload.verification_status,
        notes=payload.verification_notes,
        revision=payload.revision,
    )
    await db.commit()
    return KYCResponse.model_validate(kyc)


@router.get("/passbook", response_model=MemberPassbookResponse)
async def get_my_passbook(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemberPassbookResponse:
    """Retrieve digital passbook with running balance and tamper-evident HMAC seals."""
    return await portal_service.get_digital_passbook(db, current_user.id, limit=limit, offset=offset)


@router.get("/statement")
async def get_my_statement(
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Retrieve personal financial statement reconciled to the double-entry general ledger."""
    member = await portal_service.get_user_member(db, current_user.id)
    return await report_service.member_statement(db, member.id, from_date=from_date, to_date=to_date)


@router.get("/kyc/review")
async def pending_identity_reviews(current_user: User=Depends(require_role(UserRole.ADMIN,UserRole.OFFICER)),
                                   db: AsyncSession=Depends(get_db)):
    from sqlalchemy import select
    from app.models import Member,MemberKYC
    rows = await db.execute(select(MemberKYC,Member).join(Member,Member.id==MemberKYC.member_id)
                            .where(MemberKYC.verification_status=="PENDING").order_by(MemberKYC.created_at))
    return [dict(member=m.id,name=m.full_name,number=m.member_number,kind=k.id_type,
                 suffix=k.id_number[-4:],expiry=k.id_expiry_date,revision=(k.updated_at or k.created_at).isoformat())
            for k,m in rows if m.id!=current_user.member_id]
