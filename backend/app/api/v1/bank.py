import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, require_role
from app.core.enums import UserRole
from app.models.user import User
from app.schemas.bank import (
    BankAccountCreate,
    BankAccountResponse,
    SuspenseDepositCreate,
    SuspenseDepositResponse,
    SuspenseReconcileRequest,
)
from app.services.bank_service import bank_service

router = APIRouter()


@router.get("/suspense", response_model=list[SuspenseDepositResponse])
async def list_suspense(
    status_filter: str | None = None,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.CASHIER, UserRole.TREASURER, UserRole.AUDITOR)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[SuspenseDepositResponse]:
    suspense_lines = await bank_service.list_suspense(db, status_filter=status_filter)
    return [SuspenseDepositResponse.model_validate(s) for s in suspense_lines]


@router.post("/suspense", response_model=SuspenseDepositResponse, status_code=status.HTTP_201_CREATED)
async def park_suspense_deposit(
    payload: SuspenseDepositCreate,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.CASHIER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> SuspenseDepositResponse:
    client_ip = request.client.host if request.client else None
    suspense = await bank_service.park_suspense_deposit(
        db, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return SuspenseDepositResponse.model_validate(suspense)


@router.post("/suspense/{id}/reconcile", response_model=SuspenseDepositResponse)
async def reconcile_suspense(
    id: uuid.UUID,
    payload: SuspenseReconcileRequest,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> SuspenseDepositResponse:
    client_ip = request.client.host if request.client else None
    suspense = await bank_service.reconcile_suspense(
        db, suspense_id=id, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return SuspenseDepositResponse.model_validate(suspense)


@router.get("/accounts", response_model=list[BankAccountResponse])
async def list_bank_accounts(
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.CASHIER, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> list[BankAccountResponse]:
    accounts = await bank_service.list_bank_accounts(db)
    return [BankAccountResponse.model_validate(a) for a in accounts]


@router.post("/accounts", response_model=BankAccountResponse, status_code=status.HTTP_201_CREATED)
async def create_bank_account(
    payload: BankAccountCreate,
    request: Request,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> BankAccountResponse:
    client_ip = request.client.host if request.client else None
    account = await bank_service.create_bank_account(
        db, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return BankAccountResponse.model_validate(account)


@router.post("/imports/{line_id}/park")
async def post_import(line_id: uuid.UUID,
                      current_user: User=Depends(require_role(UserRole.ADMIN,UserRole.OFFICER,UserRole.TREASURER)),
                      db: AsyncSession=Depends(get_db)):
    row = await bank_service.post_import(db,line_id,current_user.id)
    await db.commit()
    return {"journal":row.journal_entry_id}


@router.post("/imports/{line_id}/link/{source_id}")
async def link_import(line_id: uuid.UUID,source_id: uuid.UUID,
                      current_user: User=Depends(require_role(UserRole.ADMIN,UserRole.OFFICER,UserRole.TREASURER)),
                      db: AsyncSession=Depends(get_db)):
    row = await bank_service.link_import(db,line_id,source_id,current_user.id)
    await db.commit()
    return {"journal":row.journal_entry_id}
