"""
Audit Logs API Router.

Endpoints:
    GET / — Query audit logs with pagination and filters (ADMIN and AUDITOR)
    GET /verify — Verify cryptographic audit hash chain and checkpoint integrity
    GET /verify-chain — Alias for /verify
    POST /checkpoints — Generate a new cryptographic Merkle checkpoint
    GET /checkpoints — Query cryptographic checkpoints with pagination
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit_service
from app.core.dependencies import get_db, require_role
from app.core.enums import AuditAction, UserRole
from app.core.pagination import PaginatedResult
from app.models.user import User
from app.schemas.audit import (
    AuditCheckpointResponse,
    AuditLogResponse,
    AuditVerificationResponse,
)

router = APIRouter()


@router.get("", response_model=PaginatedResult[AuditLogResponse])
async def list_audit_logs(
    user_id: uuid.UUID | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    action: AuditAction | None = Query(default=None),
    entity_id: uuid.UUID | None = Query(default=None),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    correlation_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResult[AuditLogResponse]:
    """Query system audit trail entries (ADMIN and AUDITOR)."""
    filters = {
        "user_id": user_id,
        "entity_type": entity_type,
        "action": action,
        "entity_id": entity_id,
        "from_date": from_date,
        "to_date": to_date,
        "correlation_id": correlation_id,
    }
    paged = await audit_service.list_logs(db, filters=filters, page=page, per_page=per_page)
    return PaginatedResult[AuditLogResponse](
        items=[AuditLogResponse.model_validate(entry) for entry in paged.items],
        total=paged.total,
        page=paged.page,
        per_page=paged.per_page,
        pages=paged.pages,
    )


@router.get("/verify", response_model=AuditVerificationResponse)
@router.get("/verify-chain", response_model=AuditVerificationResponse)
async def verify_chain(
    from_seq: int | None = Query(default=None, ge=1),
    to_seq: int | None = Query(default=None, ge=1),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> AuditVerificationResponse:
    """Verify cryptographic SHA-256 hash chaining and Merkle checkpoint integrity."""
    result = await audit_service.verify_chain(db, from_seq=from_seq, to_seq=to_seq)
    return AuditVerificationResponse(**result)


@router.post("/checkpoints", response_model=AuditCheckpointResponse, status_code=status.HTTP_201_CREATED)
async def create_checkpoint(
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> AuditCheckpointResponse:
    """Create a new cryptographic Merkle checkpoint over recent audit log entries."""
    checkpoint = await audit_service.create_checkpoint(db, user_id=current_user.id)
    await db.commit()
    await db.refresh(checkpoint)
    return AuditCheckpointResponse.model_validate(checkpoint)


@router.get("/checkpoints", response_model=PaginatedResult[AuditCheckpointResponse])
async def list_checkpoints(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResult[AuditCheckpointResponse]:
    """List periodic cryptographic checkpoints (ADMIN and AUDITOR)."""
    paged = await audit_service.list_checkpoints(db, page=page, per_page=per_page)
    return PaginatedResult[AuditCheckpointResponse](
        items=[AuditCheckpointResponse.model_validate(cp) for cp in paged.items],
        total=paged.total,
        page=paged.page,
        per_page=paged.per_page,
        pages=paged.pages,
    )
