"""
Settlements API Router.

Module: Member / Finance
Responsibility:
    - Expose REST API for decoupled MemberSettlement aggregate
    - Enforce Maker-Checker authorization and RBAC role boundaries
    - Support draft/pending creation, approval, and ledger-integrated disbursement
"""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, require_role
from app.core.enums import SettlementStatus, SettlementType, UserRole
from app.models.settlement import MemberSettlement
from app.models.user import User
from app.schemas.settlement import (
    SettlementApproveRequest,
    SettlementCreateRequest,
    SettlementDisburseRequest,
    SettlementResponse,
)
from app.services.settlement_service import settlement_service

router = APIRouter()


def _to_settlement_response(s: MemberSettlement) -> SettlementResponse:
    """Format MemberSettlement ORM model into SettlementResponse schema."""
    return SettlementResponse(
        id=s.id,
        member_id=s.member_id,
        member_number=s.member.member_number if s.member else None,
        member_name=s.member.full_name if s.member else None,
        settlement_type=SettlementType(s.settlement_type),
        status=SettlementStatus(s.status),
        total_approved_amount=s.total_approved_amount,
        paid_amount=s.paid_amount,
        waiting_period_end_date=s.waiting_period_end_date,
        notes=s.notes,
        created_by=s.created_by,
        approved_by=s.approved_by,
        approved_at=s.approved_at,
        disbursed_by=s.disbursed_by,
        paid_at=s.paid_at,
        journal_entry_id=s.journal_entry_id,
        created_at=s.created_at,
    )


@router.post("", response_model=SettlementResponse, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=SettlementResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_settlement(
    payload: SettlementCreateRequest,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.CASHIER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> SettlementResponse:
    """
    Create a new decoupled member settlement request in PENDING_APPROVAL status.
    Enforces UBR-1 (explicit positive approved amount) and UBR-8 (partial withdrawal gating).
    """
    client_ip = request.client.host if request.client else None
    settlement = await settlement_service.create_settlement(
        db,
        data=payload,
        user_id=current_user.id,
        ip_address=client_ip,
    )
    await db.commit()
    loaded = await settlement_service.get_settlement(db, settlement.id)
    return _to_settlement_response(loaded)


@router.post("/{settlement_id}/approve", response_model=SettlementResponse, status_code=status.HTTP_200_OK)
async def approve_settlement(
    settlement_id: uuid.UUID,
    request: Request,
    payload: SettlementApproveRequest | None = None,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> SettlementResponse:
    """
    Approve a pending member settlement.
    Enforces Maker-Checker invariant: approved_by != created_by (raises 403 on self-approval).
    """
    client_ip = request.client.host if request.client else None
    notes = payload.notes if payload else None
    settlement = await settlement_service.approve_settlement(
        db,
        settlement_id=settlement_id,
        user_id=current_user.id,
        notes=notes,
        ip_address=client_ip,
    )
    await db.commit()
    loaded = await settlement_service.get_settlement(db, settlement.id)
    return _to_settlement_response(loaded)


@router.post("/{settlement_id}/disburse", response_model=SettlementResponse, status_code=status.HTTP_200_OK)
async def disburse_settlement(
    settlement_id: uuid.UUID,
    payload: SettlementDisburseRequest,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.CASHIER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> SettlementResponse:
    """
    Disburse funds against an approved settlement and post balanced journal entry to the ledger.
    Enforces UBR-1 waiting period check and remaining balance bounds.
    """
    client_ip = request.client.host if request.client else None
    settlement = await settlement_service.disburse_settlement(
        db,
        settlement_id=settlement_id,
        data=payload,
        user_id=current_user.id,
        ip_address=client_ip,
    )
    await db.commit()
    loaded = await settlement_service.get_settlement(db, settlement.id)
    return _to_settlement_response(loaded)


@router.get("/{settlement_id}", response_model=SettlementResponse, status_code=status.HTTP_200_OK)
async def get_settlement(
    settlement_id: uuid.UUID,
    current_user: User = Depends(
        require_role(
            UserRole.ADMIN,
            UserRole.OFFICER,
            UserRole.CASHIER,
            UserRole.AUDITOR,
            UserRole.TREASURER,
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> SettlementResponse:
    """Retrieve full details of a member settlement aggregate."""
    settlement = await settlement_service.get_settlement(db, settlement_id)
    return _to_settlement_response(settlement)


@router.get("", response_model=list[SettlementResponse], status_code=status.HTTP_200_OK)
@router.get("/", response_model=list[SettlementResponse], status_code=status.HTTP_200_OK, include_in_schema=False)
async def list_settlements(
    member_id: uuid.UUID | None = Query(default=None, description="Filter by member UUID"),
    settlement_status: SettlementStatus | None = Query(
        default=None, alias="status", description="Filter by settlement status"
    ),
    current_user: User = Depends(
        require_role(
            UserRole.ADMIN,
            UserRole.OFFICER,
            UserRole.CASHIER,
            UserRole.AUDITOR,
            UserRole.TREASURER,
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> list[SettlementResponse]:
    """List and filter member settlements by member UUID or status."""
    status_str = settlement_status.value if settlement_status else None
    settlements = await settlement_service.list_settlements(
        db,
        member_id=member_id,
        status=status_str,
    )
    return [_to_settlement_response(s) for s in settlements]
