"""Work queues are derived from source status. Month-end sign-off never posts or locks journals."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from app.services.document_vault_service import document_vault_service
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit_event
from app.core.dependencies import get_db, require_role
from app.core.enums import UserRole
from app.core.exceptions import BusinessValidationError, DuplicateError
from app.models.approval import ApprovalRequest
from app.models.bank_statement_line import BankStatementLine
from app.models.expense import Expense
from app.models.review import Review
from app.models.settlement import MemberSettlement
from app.models.user import User

router = APIRouter()
EDIT = (UserRole.ADMIN, UserRole.TREASURER, UserRole.OFFICER)
READ = (*EDIT, UserRole.AUDITOR)
MONTH = r"^[0-9]{4}-(0[1-9]|1[012])$"
CHECKS = {
    "bank": ("Reconcile statement balances", "/bank-reconciliation"),
    "dues": ("Review scheduled dues", "/contributions"),
    "expenses": ("Review outstanding vouchers", "/expenses"),
    "trial": ("Verify trial balance", "/reports"),
    "audit": ("Record board review", "/governance"),
}


class Change(BaseModel):
    key: str = Field(max_length=80)
    owner: uuid.UUID | None = None
    due: date | None = None
    evidence: str = Field(default="", max_length=160)
    complete: bool = False
    version: int = Field(ge=0)


async def sources(db, period):
    tasks = {f"close/{period}/{code}": (name, path) for code, (name, path) in CHECKS.items()}
    for row in await db.scalars(select(Expense).where(Expense.status == "SUBMITTED")):
        tasks[f"expense/{row.id}"] = (f"Voucher · {row.vendor} · ETB {row.amount:,.2f}", "/expenses")
    for row in await db.scalars(select(ApprovalRequest).where(
        ApprovalRequest.current_status.in_(["PENDING_L1", "PENDING_L2"])
    )):
        tasks[f"approval/{row.id}"] = (f"{row.entity_type} · {row.current_status} · ETB {row.amount:,.2f}", "/approvals")
    for row in await db.scalars(select(BankStatementLine).where(
        BankStatementLine.status.in_(["SUSPENSE", "UNRECONCILED"])
    )):
        tasks[f"bank/{row.id}"] = (f"Deposit · {row.bank_reference} · ETB {row.amount:,.2f}", "/bank-reconciliation")
    for row in await db.scalars(select(MemberSettlement).where(
        MemberSettlement.status.in_(["PENDING_APPROVAL", "APPROVED", "PARTIALLY_PAID"])
    )):
        tasks[f"settlement/{row.id}"] = (f"Settlement · {row.status} · ETB {row.total_approved_amount:,.2f}", f"/members/{row.member_id}")
    return tasks


async def owners(db):
    return {u.id: u.full_name for u in await db.scalars(
        select(User).where(User.is_active.is_(True), User.role.in_(READ)).order_by(User.full_name)
    )}


def state(row):
    return dict(owner=str(row.owner) if row.owner else None, due=row.due.isoformat() if row.due else None,
                evidence=row.evidence, completed_by=str(row.completed_by) if row.completed_by else None,
                version=row.version)


@router.get("")
async def inbox(period: str = Query(pattern=MONTH), user: User = Depends(require_role(*READ)),
                db: AsyncSession = Depends(get_db)):
    tasks = await sources(db, period)
    saved = {row.key: state(row) for row in await db.scalars(select(Review).where(Review.key.in_(tasks)))}
    return {"owners": await owners(db), "items": [
        {"key": key, "title": title, "path": path, "version": 0, **saved.get(key, {})}
        for key, (title, path) in tasks.items()
    ]}


@router.put("")
async def update(change: Change, period: str = Query(pattern=MONTH),
                 user: User = Depends(require_role(*EDIT)), db: AsyncSession = Depends(get_db)):
    if change.key not in await sources(db, period):
        raise BusinessValidationError("Item is no longer pending. Refresh the queue.")
    if change.owner and change.owner not in await owners(db):
        raise BusinessValidationError("Select an active reviewer.")
    if change.complete and (not change.key.startswith("close/") or not change.evidence.strip()):
        raise BusinessValidationError("Only checklist tasks with evidence can be completed here.")
    if change.evidence.strip().startswith("vault/"):
        try:
            doc_id = uuid.UUID(change.evidence.strip()[6:])
        except ValueError as exc:
            raise BusinessValidationError("Choose a valid vault document.") from exc
        await document_vault_service.get_document_metadata(db, doc_id, user)
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(4171, hashtext(:key))"), {"key": change.key})
    row = await db.scalar(select(Review).where(Review.key == change.key).with_for_update())
    old = state(row) if row else None
    if change.version != (row.version if row else 0):
        raise DuplicateError("review version", str(change.version))
    if not row:
        row = Review(key=change.key)
        db.add(row)
    row.version = change.version + 1
    row.owner, row.due = change.owner, change.due
    row.evidence = change.evidence.strip()
    row.completed_by = user.id if change.complete else None
    await db.flush()
    await log_audit_event(db, user_id=user.id, action="UPDATE" if old else "CREATE",
                          entity_type="Review", entity_id=row.id, old_values=old,
                          new_values={"key": row.key, **state(row)})
    await db.commit()
    return {"saved": True}
