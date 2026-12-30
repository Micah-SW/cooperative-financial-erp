import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select
from app.models.expense import Expense

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import ExpenseCategory, UserRole
from app.core.pagination import PaginatedResult
from app.models.user import User
from app.schemas.expense import (
    ExpenseApproveRequest,
    ExpenseCreate,
    ExpenseDisburseRequest,
    ExpenseRejectRequest,
    ExpenseResponse,
)
from app.services.expense_service import expense_service

router = APIRouter()


@router.get("/summary")
async def summary(category: ExpenseCategory | None = None, db: AsyncSession = Depends(get_db)):
    """All vouchers in the selected category across the entire register."""
    paid = Expense.status == "DISBURSED"
    query = select(
        func.count().filter(Expense.status == "SUBMITTED"),
        func.count().filter(Expense.status == "APPROVED"),
        func.count().filter(paid),
        func.sum(Expense.amount).filter(paid),
    )
    if category:
        query = query.where(Expense.category == category.value)
    values = (await db.execute(query)).one()
    return {"pendingCount": values[0], "approvedCount": values[1], "disbursedCount": values[2],
            "totalDisbursed": f"{values[3] or 0:.2f}"}


@router.get("", response_model=PaginatedResult[ExpenseResponse])
async def list_expenses(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    fund_id: uuid.UUID | None = Query(default=None),
    category: ExpenseCategory | None = Query(default=None),
    project_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResult[ExpenseResponse]:
    paged = await expense_service.list_expenses(
        db, fund_id=fund_id, category=category, project_id=project_id, page=page, per_page=per_page
    )
    return PaginatedResult[ExpenseResponse](
        items=[ExpenseResponse.model_validate(e) for e in paged.items],
        total=paged.total,
        page=paged.page,
        per_page=paged.per_page,
        pages=paged.pages,
    )


@router.post("", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
async def create_expense(
    payload: ExpenseCreate,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.CASHIER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> ExpenseResponse:
    client_ip = request.client.host if request.client else None
    expense = await expense_service.create_expense(
        db, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return ExpenseResponse.model_validate(expense)


@router.get("/{id}", response_model=ExpenseResponse)
async def get_expense(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExpenseResponse:
    expense = await expense_service.get_expense(db, id)
    return ExpenseResponse.model_validate(expense)


@router.post("/{id}/approve", response_model=ExpenseResponse)
async def approve_expense(
    id: uuid.UUID,
    payload: ExpenseApproveRequest | None = None,
    request: Request = None,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> ExpenseResponse:
    client_ip = request.client.host if request and request.client else None
    notes = payload.notes if payload else None
    expense = await expense_service.approve_expense(
        db, expense_id=id, user_id=current_user.id, notes=notes, ip_address=client_ip
    )
    await db.commit()
    return ExpenseResponse.model_validate(expense)


@router.post("/{id}/disburse", response_model=ExpenseResponse)
async def disburse_expense(
    id: uuid.UUID,
    payload: ExpenseDisburseRequest | None = None,
    request: Request = None,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.CASHIER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> ExpenseResponse:
    client_ip = request.client.host if request and request.client else None
    expense = await expense_service.disburse_expense(
        db, expense_id=id, user_id=current_user.id, data=payload, ip_address=client_ip
    )
    await db.commit()
    return ExpenseResponse.model_validate(expense)


@router.post("/{id}/reject", response_model=ExpenseResponse)
async def reject_expense(
    id: uuid.UUID,
    payload: ExpenseRejectRequest,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> ExpenseResponse:
    client_ip = request.client.host if request.client else None
    expense = await expense_service.reject_expense(
        db, expense_id=id, reason=payload.reason, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return ExpenseResponse.model_validate(expense)
