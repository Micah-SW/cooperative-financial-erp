"""
Property Maintenance Work Orders API Router.

Manages property maintenance lifecycle (reported -> approved -> completed)
and automates expense voucher disbursement with ledger integration (Dr 5010 Operating Expense, Cr 1010 Bank).
"""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.core.exceptions import NotFoundException
from app.models.rental import MaintenanceWorkOrder
from app.models.user import User
from app.schemas.capability_expansion import (
    MaintenanceWorkOrderCreate,
    MaintenanceWorkOrderResponse,
    WorkOrderCompleteRequest,
)
from app.services.maintenance_service import maintenance_service

router = APIRouter()


@router.post("", response_model=MaintenanceWorkOrderResponse, status_code=status.HTTP_201_CREATED)
async def create_work_order(
    payload: MaintenanceWorkOrderCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceWorkOrderResponse:
    """Create a new property maintenance work order."""
    wo = await maintenance_service.create_work_order(db, payload, current_user.id)
    await db.commit()
    return MaintenanceWorkOrderResponse.model_validate(wo)


@router.get("", response_model=list[MaintenanceWorkOrderResponse])
async def list_work_orders(
    property_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MaintenanceWorkOrderResponse]:
    """List maintenance work orders."""
    stmt = select(MaintenanceWorkOrder).order_by(MaintenanceWorkOrder.created_at.desc())
    if property_id:
        stmt = stmt.where(MaintenanceWorkOrder.property_id == property_id)
    if status_filter:
        stmt = stmt.where(MaintenanceWorkOrder.status == status_filter)
    orders = (await db.execute(stmt)).scalars().all()
    return [MaintenanceWorkOrderResponse.model_validate(o) for o in orders]


@router.get("/{order_id}", response_model=MaintenanceWorkOrderResponse)
async def get_work_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceWorkOrderResponse:
    """Retrieve details of a maintenance work order."""
    stmt = select(MaintenanceWorkOrder).where(MaintenanceWorkOrder.id == order_id)
    wo = (await db.execute(stmt)).scalar_one_or_none()
    if not wo:
        raise NotFoundException("Maintenance work order not found.")
    return MaintenanceWorkOrderResponse.model_validate(wo)


@router.post("/{order_id}/approve", response_model=MaintenanceWorkOrderResponse)
async def approve_work_order(
    order_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceWorkOrderResponse:
    """Approve maintenance work order execution."""
    wo = await maintenance_service.approve_work_order(db, order_id, current_user.id)
    await db.commit()
    return MaintenanceWorkOrderResponse.model_validate(wo)


@router.post("/{order_id}/complete", response_model=MaintenanceWorkOrderResponse)
async def complete_work_order(
    order_id: uuid.UUID,
    payload: WorkOrderCompleteRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceWorkOrderResponse:
    """
    Complete maintenance work order with actual costs and disburse expense voucher.
    Automatically posts Dr 5010 (Operating Expense), Cr 1010 (Bank).
    """
    wo = await maintenance_service.complete_work_order(
        db=db,
        work_order_id=order_id,
        actual_cost=payload.actual_cost,
        bank_account_id=payload.bank_account_id,
        user_id=current_user.id,
        notes=payload.notes,
    )
    await db.commit()
    return MaintenanceWorkOrderResponse.model_validate(wo)
