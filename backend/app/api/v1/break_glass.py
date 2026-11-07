"""
2-Person Break-Glass Emergency Recovery API Router.

Endpoints:
    POST /break-glass/initiate — Initiate an emergency break-glass incident
    GET /break-glass/incidents — List break-glass incidents
    GET /break-glass/incidents/{incident_id} — Get incident status and approval counts
    POST /break-glass/incidents/{incident_id}/approve — Trustee approval (2-of-3 quorum)
    POST /break-glass/incidents/{incident_id}/execute — Execute password rotation with emergency token
    GET /break-glass/trustees — List active designated cooperative trustees
"""

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db
from app.schemas.break_glass import (
    BreakGlassApproveRequest,
    BreakGlassApproveResponse,
    BreakGlassExecuteRequest,
    BreakGlassIncidentResponse,
    BreakGlassInitiateRequest,
    TrusteeResponse,
)
from app.services.break_glass_service import break_glass_service

router = APIRouter()


@router.post("/initiate", response_model=BreakGlassIncidentResponse, status_code=status.HTTP_201_CREATED)
async def initiate_incident(
    data: BreakGlassInitiateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> BreakGlassIncidentResponse:
    """Initiate an emergency break-glass incident (15-minute challenge window)."""
    client_ip = request.client.host if request.client else None
    incident = await break_glass_service.initiate_incident(
        db,
        target_user_identifier=data.target_user_identifier,
        initiator_name=data.initiator_name,
        initiator_email=data.initiator_email,
        reason=data.reason,
        client_ip=client_ip,
    )
    await db.commit()
    await db.refresh(incident)
    return BreakGlassIncidentResponse.model_validate(incident)


@router.get("/incidents", response_model=list[BreakGlassIncidentResponse])
async def list_incidents(
    status_filter: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[BreakGlassIncidentResponse]:
    """List break-glass incidents."""
    incidents = await break_glass_service.list_incidents(db, status_filter=status_filter)
    return [BreakGlassIncidentResponse.model_validate(inc) for inc in incidents]


@router.post("/incidents/{incident_id}/approve", response_model=BreakGlassApproveResponse)
async def approve_incident(
    incident_id: str,
    data: BreakGlassApproveRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> BreakGlassApproveResponse:
    """Submit trustee approval for an emergency break-glass incident."""
    client_ip = request.client.host if request.client else None
    res = await break_glass_service.approve_incident(
        db,
        incident_identifier=incident_id,
        trustee_identifier=data.trustee_identifier,
        passphrase=data.passphrase,
        ip_address=client_ip,
        notes=data.notes,
    )
    await db.commit()
    return BreakGlassApproveResponse(**res)


@router.post("/incidents/{incident_id}/execute")
async def execute_recovery(
    incident_id: str,
    data: BreakGlassExecuteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Execute administrative credential rotation using the 2-of-3 trustee emergency recovery token."""
    client_ip = request.client.host if request.client else None
    res = await break_glass_service.execute_recovery(
        db,
        incident_identifier=incident_id,
        emergency_token=data.emergency_token,
        new_password=data.new_password,
        ip_address=client_ip,
    )
    await db.commit()
    return res


@router.get("/trustees", response_model=list[TrusteeResponse])
async def list_trustees(
    db: AsyncSession = Depends(get_db),
) -> list[TrusteeResponse]:
    """List active designated cooperative trustees."""
    trustees = await break_glass_service.list_trustees(db)
    return [TrusteeResponse.model_validate(t) for t in trustees]
