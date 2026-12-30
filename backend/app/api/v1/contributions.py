import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select
from app.models.contribution import Contribution

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import ContributionStatus, UserRole
from app.core.pagination import PaginatedResult
from app.models.user import User
from app.schemas.contribution import (
    ContributionCreate,
    ContributionResponse,
    ContributionReverse,
    ContributionVerify,
)
from app.services.contribution_service import contribution_service

router = APIRouter()


@router.get("/summary")
async def summary(db: AsyncSession = Depends(get_db)):
    """Verified lifetime deposits and current queue, independent of list paging."""
    from app.services.controls import rules
    policy=await rules(db)
    verified = Contribution.status == "VERIFIED"
    values = (await db.execute(select(
        func.sum(Contribution.total_amount).filter(verified),
        func.sum(Contribution.member_amount).filter(verified),
        func.sum(Contribution.operating_amount).filter(verified),
        func.count().filter(Contribution.status == "RECORDED"),
    ))).one()
    return {"refundable":f"{policy.refundable:.2f}","operating":f"{policy.operating:.2f}","totalInflow": f"{values[0] or 0:.2f}", "savingsPool": f"{values[1] or 0:.2f}",
            "operatingDues": f"{values[2] or 0:.2f}", "pendingCount": values[3]}


@router.get("", response_model=PaginatedResult[ContributionResponse])
async def list_contributions(
    page: int = Query(default=1, ge=1, description="Page number"),
    per_page: int = Query(default=25, ge=1, le=100, description="Items per page"),
    member_id: uuid.UUID | None = Query(default=None),
    status: ContributionStatus | None = Query(default=None),
    period: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResult[ContributionResponse]:
    paged = await contribution_service.list_contributions(
        db,
        member_id=member_id,
        status=status,
        period=period,
        page=page,
        per_page=per_page,
    )
    return PaginatedResult[ContributionResponse](
        items=[ContributionResponse.model_validate(c) for c in paged.items],
        total=paged.total,
        page=paged.page,
        per_page=paged.per_page,
        pages=paged.pages,
    )


@router.post("", response_model=ContributionResponse, status_code=status.HTTP_201_CREATED)
async def record_contribution(
    payload: ContributionCreate,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.CASHIER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> ContributionResponse:
    client_ip = request.client.host if request.client else None
    contrib = await contribution_service.record_contribution(
        db, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return ContributionResponse.model_validate(contrib)


@router.get("/{id}", response_model=ContributionResponse)
async def get_contribution(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContributionResponse:
    contrib = await contribution_service.get_contribution(db, id)
    return ContributionResponse.model_validate(contrib)


@router.post("/{id}/verify", response_model=ContributionResponse)
async def verify_contribution(
    id: uuid.UUID,
    payload: ContributionVerify,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> ContributionResponse:
    client_ip = request.client.host if request.client else None
    contrib = await contribution_service.verify_contribution(
        db, contribution_id=id, user_id=current_user.id, notes=payload.notes, ip_address=client_ip
    )
    await db.commit()
    return ContributionResponse.model_validate(contrib)


@router.post("/{id}/reverse", response_model=ContributionResponse)
async def reverse_contribution(
    id: uuid.UUID,
    payload: ContributionReverse,
    request: Request,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ContributionResponse:
    client_ip = request.client.host if request.client else None
    contrib = await contribution_service.reverse_contribution(
        db, contribution_id=id, reason=payload.reason, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return ContributionResponse.model_validate(contrib)
