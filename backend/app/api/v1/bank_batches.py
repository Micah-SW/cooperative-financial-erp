"""
Bank Statement Ingestion & Suspense Split Reconciliation API Router.

Enables statement CSV/batch ingestion, multi-factor heuristic candidate matching,
and split reconciliation workflows.
Strictly quarantines UBR-9 and UBR-16: match suggestions are non-binding.
"""

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, require_role
from app.core.enums import UserRole
from app.core.exceptions import NotFoundException
from app.models.bank_statement_batch import BankStatementBatch
from app.models.user import User
from app.schemas.capability_expansion import (
    BankStatementBatchResponse,
    BankStatementSplitResponse,
    SplitReconciliationRequest,
    StatementMatchSuggestionResponse,
)
from app.services.bank_matching_service import bank_matching_service

router = APIRouter()


@router.post("/batches/preview")
async def preview_statement(
    bank_account_id: uuid.UUID | None = Form(None),
    file: UploadFile = File(...),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.CASHIER)),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    content = await file.read(2_000_001)
    if (file.filename or "").lower().endswith(".xml"):
        from app.models import BankAccount
        from app.services.camt import credit_csv

        bank = await db.get(BankAccount, bank_account_id) if bank_account_id else None
        if not bank or not bank.is_active:
            raise NotFoundException("Select an active account before opening XML.")
        content = credit_csv(content, bank.account_number)
    return await bank_matching_service.preview(db, content)


@router.post("/batches/upload", response_model=BankStatementBatchResponse, status_code=status.HTTP_201_CREATED)
async def upload_statement_batch(
    bank_account_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.CASHIER)),
    db: AsyncSession = Depends(get_db),
) -> BankStatementBatchResponse:
    """Ingest a commercial bank statement CSV file (CBE, Awash, Dashen)."""
    content = await file.read(2_000_001)
    batch = await bank_matching_service.create_statement_batch(
        db=db,
        bank_account_id=bank_account_id,
        filename=file.filename or "statement.csv",
        content=content,
        file_format="CAMT053" if (file.filename or "").lower().endswith(".xml") else "CSV",
        uploaded_by=current_user.id,
    )
    await db.commit()
    return BankStatementBatchResponse.model_validate(batch)


@router.get("/batches", response_model=list[BankStatementBatchResponse])
async def list_statement_batches(
    bank_account_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> list[BankStatementBatchResponse]:
    """List ingested bank statement batches."""
    stmt = select(BankStatementBatch).order_by(BankStatementBatch.created_at.desc())
    if bank_account_id:
        stmt = stmt.where(BankStatementBatch.bank_account_id == bank_account_id)
    batches = (await db.execute(stmt)).scalars().all()
    return [BankStatementBatchResponse.model_validate(b) for b in batches]


@router.get("/batches/{batch_id}", response_model=BankStatementBatchResponse)
async def get_statement_batch(
    batch_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.CASHIER, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> BankStatementBatchResponse:
    """Retrieve details of a statement batch."""
    stmt = select(BankStatementBatch).where(BankStatementBatch.id == batch_id)
    batch = (await db.execute(stmt)).scalar_one_or_none()
    if not batch:
        raise NotFoundException("Statement batch not found.")
    return BankStatementBatchResponse.model_validate(batch)


@router.post("/batches/{batch_id}/match", response_model=list[StatementMatchSuggestionResponse])
async def run_batch_matching(
    batch_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> list[StatementMatchSuggestionResponse]:
    """
    Run 5-tier heuristic candidate matching on unverified lines.
    STRICT UBR-9/16: Suggestions are purely advisory until confirmed.
    """
    suggestions = await bank_matching_service.run_matching_engine(db, batch_id)
    await db.commit()
    return suggestions


@router.post("/lines/{line_id}/split", response_model=list[BankStatementSplitResponse])
async def split_statement_line(
    line_id: uuid.UUID,
    payload: SplitReconciliationRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> list[BankStatementSplitResponse]:
    """Split lump-sum deposit across multiple member contributions or rental payments."""
    splits = await bank_matching_service.create_split_reconciliation(
        db=db,
        line_id=line_id,
        splits_in=payload.splits,
        user_id=current_user.id,
    )
    await db.commit()
    return [BankStatementSplitResponse.model_validate(s) for s in splits]
