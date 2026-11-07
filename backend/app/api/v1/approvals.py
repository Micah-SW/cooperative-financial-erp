"""
Multi-Level Maker-Checker & Approvals API Router.

Enforces tiered monetary thresholds, dual-authorization on spends > ETB 50,000,
strict prohibition of self-approval (approver != creator), and NIST SP 800-92 audit linkage.
"""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.models.user import User
from app.schemas.capability_expansion import (
    ApprovalActionRequest,
    ApprovalPolicyCreate,
    ApprovalPolicyResponse,
    ApprovalRejectRequest,
    ApprovalRequestCreate,
    ApprovalRequestResponse,
)
from app.services.maker_checker_service import maker_checker_service

router = APIRouter()


@router.post("/policies", response_model=ApprovalPolicyResponse, status_code=status.HTTP_201_CREATED)
async def create_policy(
    payload: ApprovalPolicyCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> ApprovalPolicyResponse:
    """Create a new tiered approval policy (Admin only)."""
    policy = await maker_checker_service.create_policy(db, payload, current_user.id)
    await db.commit()
    return ApprovalPolicyResponse.model_validate(policy)


@router.get("/policies", response_model=list[ApprovalPolicyResponse])
async def list_policies(
    category: str | None = Query(default=None),
    is_active: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ApprovalPolicyResponse]:
    """List tiered approval policies."""
    policies = await maker_checker_service.list_policies(db, category=category, is_active=is_active)
    return [ApprovalPolicyResponse.model_validate(p) for p in policies]


@router.post("/requests", response_model=ApprovalRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_approval_request(
    payload: ApprovalRequestCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.CASHIER)),
    db: AsyncSession = Depends(get_db),
) -> ApprovalRequestResponse:
    """Submit a financial mutation or disbursement for Maker-Checker authorization."""
    req = await maker_checker_service.create_request(db, payload, current_user.id)
    await db.commit()
    return ApprovalRequestResponse.model_validate(req)


@router.get("/requests", response_model=list[ApprovalRequestResponse])
async def list_approval_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    entity_type: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ApprovalRequestResponse]:
    """List approval requests."""
    requests = await maker_checker_service.list_requests(db, status=status_filter, entity_type=entity_type)
    return [ApprovalRequestResponse.model_validate(r) for r in requests]


@router.get("/requests/{request_id}", response_model=ApprovalRequestResponse)
async def get_approval_request(
    request_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApprovalRequestResponse:
    """Retrieve details of an approval request with audit history."""
    req = await maker_checker_service.get_request(db, request_id)
    return ApprovalRequestResponse.model_validate(req)


@router.post("/requests/{request_id}/approve", response_model=ApprovalRequestResponse)
async def approve_request(
    request_id: uuid.UUID,
    payload: ApprovalActionRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ApprovalRequestResponse:
    """
    Approve Maker-Checker authorization request.
    Strictly prevents self-approval (approver != creator) and enforces distinct dual sign-offs.
    """
    req = await maker_checker_service.approve_request(db, request_id, current_user, notes=payload.notes)
    await db.commit()
    return ApprovalRequestResponse.model_validate(req)


@router.post("/requests/{request_id}/reject", response_model=ApprovalRequestResponse)
async def reject_request(
    request_id: uuid.UUID,
    payload: ApprovalRejectRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ApprovalRequestResponse:
    """Reject Maker-Checker request with mandatory justification."""
    req = await maker_checker_service.reject_request(db, request_id, current_user, rejection_reason=payload.rejection_reason)
    await db.commit()
    return ApprovalRequestResponse.model_validate(req)
