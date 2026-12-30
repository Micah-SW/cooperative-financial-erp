"""
Transactions / Double-Entry Ledger API Router.

Endpoints:
    POST   /                — Post a balanced double-entry journal entry
    POST   /{id}/reverse    — Reverse a posted journal entry symmetrically
    GET    /                — List journal entries
    GET    /trial-balance   — Get current trial balance
    GET    /{id}            — Get journal entry detail
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import get_db, require_role
from app.core.enums import UserRole
from app.core.exceptions import NotFoundError
from app.models.ledger import JournalEntry, JournalLine
from app.models.user import User
from app.schemas.ledger import (
    JournalEntryCreate,
    JournalEntryResponse,
    JournalEntryReverseRequest,
    JournalLineResponse,
    TrialBalanceResponse,
)
from app.services.ledger_service import ledger_service
from app.services.controls import require_signoff, bind_signoff, rules
from app.core.exceptions import BusinessValidationError

router = APIRouter()


def _to_entry_response(entry: JournalEntry) -> JournalEntryResponse:
    lines = []
    total = 0
    for l in sorted(entry.lines, key=lambda x: x.line_no):
        acc_code = l.account.code if l.account else None
        acc_name = l.account.name if l.account else None
        lines.append(
            JournalLineResponse(
                id=l.id,
                journal_entry_id=l.journal_entry_id,
                line_no=l.line_no,
                account_id=l.account_id,
                account_code=acc_code,
                account_name=acc_name,
                fund_id=l.fund_id,
                member_id=l.member_id,
                project_id=l.project_id,
                bank_account_id=l.bank_account_id,
                debit_amount=l.debit_amount,
                credit_amount=l.credit_amount,
                description=l.description,
            )
        )
        total += l.debit_amount

    return JournalEntryResponse(
        id=entry.id,
        entry_date=entry.entry_date,
        posted_at=entry.posted_at,
        source_type=entry.source_type,
        source_id=entry.source_id,
        entry_type=entry.entry_type,
        description=entry.description,
        idempotency_key=entry.idempotency_key,
        payload_hash=entry.payload_hash,
        reversal_of_entry_id=entry.reversal_of_entry_id,
        created_by=entry.created_by,
        total_amount=total,
        lines=lines,
    )


@router.post("", response_model=JournalEntryResponse, status_code=status.HTTP_201_CREATED)
async def post_journal_entry(
    payload: JournalEntryCreate,
    request: Request,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.CASHIER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> JournalEntryResponse:
    """Post a balanced double-entry journal entry."""
    client_ip = request.client.host if request.client else None
    if payload.reference_type in ("TRADE","CUT_OFF_IMPORT") or payload.entry_type=="OPENING_BALANCE":
        raise BusinessValidationError("Use the independently reviewed trade register.")
    if (await rules(db)).strict and (current_user.role!="OFFICER" or payload.reference_type!="GENERAL"):
        raise BusinessValidationError("Only an officer may submit a manual GENERAL journal in strict mode.")
    approval = await require_signoff(db,current_user.id,"Journal",payload.idempotency_key,
                                     sum(line.debit for line in payload.lines), journal=payload.model_dump_json())
    entry = await ledger_service.post_journal_entry(
        db,
        data=payload,
        user_id=current_user.id,
        ip_address=client_ip,
    )
    await bind_signoff(db,current_user.id,approval,entry.id)
    await db.commit()
    # Refresh to load lines and accounts
    stmt = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines).selectinload(JournalLine.account))
        .where(JournalEntry.id == entry.id)
    )
    loaded = (await db.execute(stmt)).scalar_one()
    return _to_entry_response(loaded)


@router.post("/{entry_id}/reverse", response_model=JournalEntryResponse, status_code=status.HTTP_200_OK)
async def reverse_journal_entry(
    entry_id: uuid.UUID,
    payload: JournalEntryReverseRequest,
    request: Request,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> JournalEntryResponse:
    """Symmetrically reverse an existing posted journal entry."""
    client_ip = request.client.host if request.client else None
    original=await db.get(JournalEntry,entry_id)
    if original and original.source_type=="TRADE":
        raise BusinessValidationError("Trade postings require a linked adjustment.")
    if original and original.source_type in ("CONTRIBUTION","SUSPENSE_CLEARING"):
        raise BusinessValidationError("Use the contribution or bank workflow to preserve balances and receipts.")
    if (await rules(db)).strict:
        if not original or original.source_type!="GENERAL" or current_user.role!="OFFICER":
            raise BusinessValidationError("In strict mode reverse business postings in the originating workflow.")
    approval = await require_signoff(db,current_user.id,"Reversal",entry_id,0,reason=payload.reason)
    reversal = await ledger_service.reverse_journal_entry(
        db,
        original_entry_id=entry_id,
        reason=payload.reason,
        reversed_by=current_user.id,
        idempotency_key=payload.idempotency_key,
        ip_address=client_ip,
    )
    await bind_signoff(db,current_user.id,approval,reversal.id)
    await db.commit()
    stmt = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines).selectinload(JournalLine.account))
        .where(JournalEntry.id == reversal.id)
    )
    loaded = (await db.execute(stmt)).scalar_one()
    return _to_entry_response(loaded)


TRANSACTION_READ_ROLES = (
    UserRole.ADMIN,
    UserRole.OFFICER,
    UserRole.AUDITOR,
    UserRole.TREASURER,
    UserRole.CASHIER,
)


@router.get("/trial-balance", response_model=TrialBalanceResponse)
async def get_trial_balance(
    as_of_date: date | None = Query(default=None),
    current_user: User = Depends(require_role(*TRANSACTION_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> TrialBalanceResponse:
    """Retrieve authoritative Trial Balance report."""
    return await ledger_service.get_trial_balance(db, as_of_date=as_of_date)


@router.get("/{entry_id}", response_model=JournalEntryResponse)
async def get_journal_entry(
    entry_id: uuid.UUID,
    current_user: User = Depends(require_role(*TRANSACTION_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> JournalEntryResponse:
    """Retrieve details of a posted journal entry."""
    stmt = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines).selectinload(JournalLine.account))
        .where(JournalEntry.id == entry_id)
    )
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if not entry:
        raise NotFoundError(f"Journal entry '{entry_id}' not found.")
    return _to_entry_response(entry)


@router.get("", response_model=list[JournalEntryResponse])
async def list_journal_entries(
    current_user: User = Depends(require_role(*TRANSACTION_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> list[JournalEntryResponse]:
    """List recent journal entries."""
    stmt = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines).selectinload(JournalLine.account))
        .order_by(JournalEntry.entry_date.desc(), JournalEntry.created_at.desc())
        .limit(100)
    )
    entries = (await db.execute(stmt)).scalars().all()
    return [_to_entry_response(e) for e in entries]
