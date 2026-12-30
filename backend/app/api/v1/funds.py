import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.models.user import User
from app.schemas.fund import (
    FundResponse,
    FundTransferCreate,
    FundTransferResponse,
)
from app.services.fund_service import fund_service

router = APIRouter()


@router.get("", response_model=list[FundResponse])
async def list_funds(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[FundResponse]:
    funds = await fund_service.list_funds(db)
    return [FundResponse.model_validate(f) for f in funds]


@router.get("/{id}", response_model=FundResponse)
async def get_fund(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FundResponse:
    fund = await fund_service.get_fund(db, id)
    from app.services.controls import reconciliation
    result = FundResponse.model_validate(fund)
    row = next(x for x in (await reconciliation(db))[0] if x.fund_id==id)
    result.reconciled = row.is_reconciled
    result.variance = row.variance
    return result


@router.post("/transfers", response_model=FundTransferResponse, status_code=status.HTTP_201_CREATED)
@router.post("/transfer", response_model=FundTransferResponse, status_code=status.HTTP_201_CREATED)
async def transfer_funds(
    payload: FundTransferCreate,
    request: Request,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> FundTransferResponse:
    client_ip = request.client.host if request.client else None
    transfer = await fund_service.transfer(
        db, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return FundTransferResponse.model_validate(transfer)
