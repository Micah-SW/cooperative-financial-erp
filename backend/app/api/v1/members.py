"""
Members API Router.

Endpoints:
    GET    /              — List members (staff)
    GET    /{id}          — Member detail (staff)
    POST   /              — Create member (ADMIN only)
    PUT    /{id}          — Update member (ADMIN only)
    PATCH  /{id}          — Update member partial (ADMIN only)
    POST   /{id}/exit     — Process member exit (ADMIN only)

See: docs/archive/specifications/api-contract.md → Members
See: docs/archive/specifications/service-contracts.md → MemberService
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, require_role
from app.core.enums import MemberStatus, UserRole
from app.core.pagination import PaginatedResult
from app.models.user import User
from app.schemas.member import (
    MemberCreate,
    MemberDetail,
    MemberExitRequest,
    MemberSummary,
    MemberUpdate,
)
from app.services.member_service import member_service
from app.schemas.settlement import SettlementCreateRequest
from app.services.settlement_service import settlement_service
from app.core.exceptions import BusinessValidationError
from decimal import Decimal
from app.services.report_service import report_service

router = APIRouter()


@router.get("", response_model=PaginatedResult[MemberSummary])
async def list_members(
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    per_page: int = Query(default=25, ge=1, le=100, description="Items per page"),
    status: MemberStatus | None = Query(default=None, description="Filter by member status"),
    search: str | None = Query(default=None, description="Search across member number, name, or phone"),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResult[MemberSummary]:
    """Retrieve a paginated directory of cooperative members (staff)."""
    paged = await member_service.list_members(
        db,
        status=status,
        search=search,
        page=page,
        per_page=per_page,
    )
    return PaginatedResult[MemberSummary](
        items=[MemberSummary.model_validate(m) for m in paged.items],
        total=paged.total,
        page=paged.page,
        per_page=paged.per_page,
        pages=paged.pages,
    )


@router.post("", response_model=MemberDetail, status_code=status.HTTP_201_CREATED)
async def create_member(
    payload: MemberCreate,
    request: Request,
    admin_user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> MemberDetail:
    """Register a new member with initial share allocation (ADMIN only)."""
    client_ip = request.client.host if request.client else None
    member = await member_service.create_member(
        db,
        data=payload,
        user_id=admin_user.id,
        ip_address=client_ip,
    )
    await db.commit()
    return MemberDetail.model_validate(member)


@router.get("/{member_id}", response_model=MemberDetail)
async def get_member_detail(
    member_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> MemberDetail:
    """Retrieve full member profile and share history (staff)."""
    member = await member_service.get_member(db, member_id)
    return MemberDetail.model_validate(member)


@router.put("/{member_id}", response_model=MemberDetail)
@router.patch("/{member_id}", response_model=MemberDetail)
async def update_member(
    member_id: uuid.UUID,
    payload: MemberUpdate,
    request: Request,
    admin_user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> MemberDetail:
    """Update mutable contact and profile fields for a member (ADMIN only)."""
    client_ip = request.client.host if request.client else None
    member = await member_service.update_member(
        db,
        member_id=member_id,
        data=payload,
        user_id=admin_user.id,
        ip_address=client_ip,
    )
    await db.commit()
    return MemberDetail.model_validate(member)


@router.post("/{member_id}/exit", response_model=MemberDetail)
async def exit_member(
    member_id: uuid.UUID,
    payload: MemberExitRequest,
    request: Request,
    admin_user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> MemberDetail:
    """Process an authorized member exit and extinguish shares (ADMIN only)."""
    client_ip = request.client.host if request.client else None
    async with db.begin_nested():
        member = await member_service.exit_member(
            db,
            member_id=member_id,
            data=payload,
            user_id=admin_user.id,
            ip_address=client_ip,
        )
        if payload.settlement_amount is not None:
            if Decimal(payload.settlement_amount) <= 0:
                raise BusinessValidationError("The documented settlement amount must be positive.")
            await settlement_service.create_settlement(
                db,
                data=SettlementCreateRequest(
                    member_id=member_id, total_approved_amount=payload.settlement_amount,
                    notes=(payload.notes or payload.exit_reason)[:1000],
                ),
                user_id=admin_user.id, ip_address=client_ip,
            )
    await db.commit()
    return MemberDetail.model_validate(member)


@router.get("/{member_id}/statement")
async def get_member_statement(
    member_id: uuid.UUID,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve real-time financial statement for member reconciling 100% to GL."""
    return await report_service.member_statement(
        db, member_id=member_id, from_date=from_date, to_date=to_date
    )

