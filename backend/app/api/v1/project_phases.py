"""
Capital Project Portfolio, Phases, Milestones & Retention Accounting API Router.

Manages mall/building capital construction phases, contractor contracts,
engineer milestone certifications, and double-entry retention accounting:
  - Disburse Milestone: Dr 1050 Mall Asset, Cr 2040 Retention Payable, Cr 1010 Bank
  - Release Retention: Dr 2040 Retention Payable, Cr 1010 Bank
"""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.models.project import (
    ContractorContract,
    ContractorRetention,
    ProjectMilestone,
    ProjectPhase,
)
from app.models.user import User
from app.schemas.capability_expansion import (
    ContractorContractCreate,
    ContractorContractResponse,
    ContractorRetentionResponse,
    MilestoneCertifyRequest,
    MilestoneDisburseRequest,
    ProjectMilestoneCreate,
    ProjectMilestoneResponse,
    ProjectPhaseCreate,
    ProjectPhaseResponse,
    RetentionReleaseRequest,
)
from app.services.project_milestone_service import project_milestone_service

router = APIRouter()


@router.post("/{project_id}/phases", response_model=ProjectPhaseResponse, status_code=status.HTTP_201_CREATED)
async def create_phase(
    project_id: uuid.UUID,
    payload: ProjectPhaseCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ProjectPhaseResponse:
    """Create a new construction phase for a capital project."""
    phase = await project_milestone_service.create_phase(db, project_id, payload, current_user.id)
    await db.commit()
    return ProjectPhaseResponse.model_validate(phase)


@router.get("/{project_id}/phases", response_model=list[ProjectPhaseResponse])
async def list_phases(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectPhaseResponse]:
    """List construction phases for a project."""
    stmt = (
        select(ProjectPhase)
        .where(ProjectPhase.project_id == project_id)
        .order_by(ProjectPhase.phase_number.asc())
    )
    phases = (await db.execute(stmt)).scalars().all()
    return [ProjectPhaseResponse.model_validate(p) for p in phases]


@router.post("/{project_id}/contracts", response_model=ContractorContractResponse, status_code=status.HTTP_201_CREATED)
async def create_contract(
    project_id: uuid.UUID,
    payload: ContractorContractCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ContractorContractResponse:
    """Register a contractor agreement with retention percentage withholding."""
    contract = await project_milestone_service.create_contract(db, project_id, payload, current_user.id)
    await db.commit()
    return ContractorContractResponse.model_validate(contract)


@router.get("/{project_id}/contracts", response_model=list[ContractorContractResponse])
async def list_contracts(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ContractorContractResponse]:
    """List contractor contracts for a project."""
    stmt = (
        select(ContractorContract)
        .where(ContractorContract.project_id == project_id)
        .order_by(ContractorContract.signed_date.desc())
    )
    contracts = (await db.execute(stmt)).scalars().all()
    return [ContractorContractResponse.model_validate(c) for c in contracts]


@router.post("/contracts/{contract_id}/milestones", response_model=ProjectMilestoneResponse, status_code=status.HTTP_201_CREATED)
async def create_milestone(
    contract_id: uuid.UUID,
    payload: ProjectMilestoneCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ProjectMilestoneResponse:
    """Create a deliverable milestone under a contractor contract."""
    milestone = await project_milestone_service.create_milestone(db, contract_id, payload, current_user.id)
    await db.commit()
    return ProjectMilestoneResponse.model_validate(milestone)


@router.get("/contracts/{contract_id}/milestones", response_model=list[ProjectMilestoneResponse])
async def list_milestones(
    contract_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectMilestoneResponse]:
    """List deliverables milestones for a contract."""
    stmt = (
        select(ProjectMilestone)
        .where(ProjectMilestone.contract_id == contract_id)
        .order_by(ProjectMilestone.milestone_number.asc())
    )
    milestones = (await db.execute(stmt)).scalars().all()
    return [ProjectMilestoneResponse.model_validate(m) for m in milestones]


@router.post("/milestones/{milestone_id}/certify", response_model=ProjectMilestoneResponse)
async def certify_milestone(
    milestone_id: uuid.UUID,
    payload: MilestoneCertifyRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ProjectMilestoneResponse:
    """Record supervising engineer certificate for completed construction milestone."""
    milestone = await project_milestone_service.certify_milestone(
        db,
        milestone_id=milestone_id,
        engineer_certificate_ref=payload.engineer_certificate_ref,
        certified_by=payload.certified_by,
        user_id=current_user.id,
    )
    await db.commit()
    return ProjectMilestoneResponse.model_validate(milestone)


@router.post("/milestones/{milestone_id}/disburse", response_model=ProjectMilestoneResponse)
async def disburse_milestone(
    milestone_id: uuid.UUID,
    payload: MilestoneDisburseRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ProjectMilestoneResponse:
    """
    Disburse milestone payment with contractor retention withheld.
    Double-entry posting:
      Dr 1050 Mall Asset (Gross Value)
      Cr 2040 Contractor Retention Payable (Retention Escrow)
      Cr 1010 Bank / Cash Control (Net Disbursed)
    """
    milestone = await project_milestone_service.disburse_milestone(
        db,
        milestone_id=milestone_id,
        approver_id=current_user.id,
        bank_account_id=payload.bank_account_id,
    )
    await db.commit()
    return ProjectMilestoneResponse.model_validate(milestone)


@router.get("/retentions", response_model=list[ContractorRetentionResponse])
async def list_retentions(
    contract_id: uuid.UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> list[ContractorRetentionResponse]:
    """List contractor retentions held or released."""
    stmt = select(ContractorRetention).order_by(ContractorRetention.release_due_date.asc())
    if contract_id:
        stmt = stmt.where(ContractorRetention.contract_id == contract_id)
    if status_filter:
        stmt = stmt.where(ContractorRetention.status == status_filter)
    retentions = (await db.execute(stmt)).scalars().all()
    return [ContractorRetentionResponse.model_validate(r) for r in retentions]


@router.post("/retentions/{retention_id}/release", response_model=ContractorRetentionResponse)
async def release_retention(
    retention_id: uuid.UUID,
    payload: RetentionReleaseRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ContractorRetentionResponse:
    """
    Release contractor retention payable after defect liability period.
    Double-entry posting: Dr 2040 Contractor Retention Payable, Cr 1010 Bank.
    """
    retention = await project_milestone_service.release_retention(
        db,
        retention_id=retention_id,
        approver_id=current_user.id,
        bank_account_id=payload.bank_account_id,
        notes=payload.notes,
    )
    await db.commit()
    return ContractorRetentionResponse.model_validate(retention)
