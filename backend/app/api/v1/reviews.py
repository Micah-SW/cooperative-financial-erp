"""Work queues are derived from source status. Month-end sign-off never posts or locks journals."""
import uuid
from decimal import Decimal
from datetime import date, timedelta
from app.services.controls import today, rules, reconciliation, closed_through, lock
from app.models import MemberKYC, Lease, MaintenanceWorkOrder, RentInvoice, ContractorRetention, Project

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
    from app.services.trade import register, accepted, used
    trade = await register(db)
    tasks = {f"close/{period}/{code}": (name, path) for code, (name, path) in CHECKS.items()}
    from app.models import Control
    responses=set(await db.scalars(select(Control.key).where(Control.kind.in_(["response","result"]))))
    for inquiry in await db.scalars(select(Control).where(Control.kind=="inquiry")):
        if "response/"+str(inquiry.id) not in responses:
            tasks[f"inquiry/{inquiry.id}"]=(f"Member request · {inquiry.payload['kind']} · {inquiry.through}","/enterprise")
    for item in accepted(trade):
        if item["kind"]=="Decision" and item["due"]<=str(today()) and "result/"+item["id"] not in responses:
            tasks["decision/"+item["id"]]=(f"Decision due · {item['reference']}","/enterprise")
        if item["kind"] in ("Bill","Invoice","Asset") and item["due"] < str(today()) and used(trade,item,["Settlement"]) < Decimal(item["amount"]):
            tasks[f"trade/{item['id']}"] = (f"Overdue {item['kind']} · {item['reference']}", "/enterprise")
    for row in await db.scalars(select(Expense).where(Expense.status == "SUBMITTED")):
        tasks[f"expense/{row.id}"] = (f"Voucher · {row.vendor} · ETB {row.amount:,.2f}", "/expenses")
    for row in await db.scalars(select(ApprovalRequest).where(
        ApprovalRequest.current_status.in_(["PENDING_L1", "PENDING_L2"])
    )):
        tasks[f"approval/{row.id}"] = (f"{row.entity_type} · {row.current_status} · ETB {row.amount:,.2f}", "/approvals")
    for row in await db.scalars(select(BankStatementLine).where(
        BankStatementLine.status.in_(["SUSPENSE", "MATCHED", "UNRECONCILED"])
    )):
        tasks[f"bank/{row.id}"] = (f"Deposit · {row.bank_reference} · ETB {row.amount:,.2f}", "/bank-reconciliation")
    for row in await db.scalars(select(MemberSettlement).where(
        MemberSettlement.status.in_(["PENDING_APPROVAL", "APPROVED", "PARTIALLY_PAID"])
    )):
        tasks[f"settlement/{row.id}"] = (f"Settlement · {row.status} · ETB {row.total_approved_amount:,.2f}", "/executive?tab=Settlements")
    now = today()
    horizon = now + timedelta(days=(await rules(db)).renewal_notice_days)
    for kyc in await db.scalars(select(MemberKYC).where(
        MemberKYC.verification_status == "VERIFIED", MemberKYC.id_expiry_date <= horizon
    )):
        label = "Expired" if kyc.id_expiry_date < now else "Renewal due"
        tasks[f"identity/{kyc.id}/{kyc.id_expiry_date}"] = (
            f"{label} · ID expiry {kyc.id_expiry_date} · {str(kyc.member_id)[:8]}", f"/members/{kyc.member_id}")
    for kyc in await db.scalars(select(MemberKYC).where(MemberKYC.verification_status=="PENDING")):
        tasks[f"identity/{kyc.id}"] = (f"Identity review · {kyc.created_at.date()} · {str(kyc.id)[:8]}", "/executive?tab=Members")
    for invoice in await db.scalars(select(RentInvoice).where(RentInvoice.status.in_(["ISSUED","PARTIALLY_PAID","OVERDUE"]), RentInvoice.due_date<now)):
        tasks[f"rent/{invoice.id}"] = (f"Overdue rent · {invoice.invoice_number} · ETB {invoice.rent_amount-invoice.paid_amount:,.2f}", "/leases")
    for lease in await db.scalars(select(Lease).where(Lease.status=="ACTIVE",Lease.lease_end<=horizon)):
        tasks[f"renew/{lease.id}"] = (f"Lease ends {lease.lease_end} · {lease.lease_number}", "/leases")
    for work in await db.scalars(select(MaintenanceWorkOrder).where(MaintenanceWorkOrder.status=="REPORTED")):
        tasks[f"repair/{work.id}"] = (f"Repair · {work.priority} · {work.title}", "/properties")
    for held in await db.scalars(select(ContractorRetention).where(ContractorRetention.status=="HELD",ContractorRetention.release_due_date<=now)):
        tasks[f"held/{held.id}"] = (f"Retention due {held.release_due_date} · ETB {held.retention_amount:,.2f}", "/projects")
    for project in await db.scalars(select(Project).where(Project.spent>=Project.budget, Project.spent>0)):
        tasks[f"budget/{project.id}"] = (f"Budget exhausted · {project.name}", "/projects")
    funds, projects = await reconciliation(db)
    for f in funds:
        if not f.is_reconciled:
            tasks[f"fund/{f.fund_id}"] = (f"Fund discrepancy · {f.fund_name} · ETB {f.variance:,.2f}", "/executive")
    for p in projects:
        if not p.is_reconciled:
            tasks[f"cost/{p.project_id}"] = (f"Cost discrepancy · {p.project_name} · ETB {p.variance:,.2f}", "/executive")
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
    if change.key.startswith("close/"):
        await lock(db)
        cutoff = await closed_through(db)
        if cutoff and period <= cutoff.strftime("%Y-%m"):
            raise BusinessValidationError("This checklist has been sealed.")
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
