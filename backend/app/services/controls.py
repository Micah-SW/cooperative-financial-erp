"""Cooperative policy versions, close barriers and read-only control comparisons."""

from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text

from app.core.audit import log_audit_event
from app.core.exceptions import BusinessValidationError
from app.models import Account, Control, Fund, FundTransfer, JournalEntry, JournalLine, Project
from app.schemas.ledger import FundReconciliationResponse, ProjectReconciliationResponse

ZERO = Decimal("0.00")


def today():
    from datetime import timedelta

    return datetime.now(timezone(timedelta(hours=3))).date()


class Rules(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(default="Cooperative", min_length=2, max_length=100)
    refundable: Decimal = Field(default=Decimal("300.00"), gt=0, max_digits=12, decimal_places=2)
    operating: Decimal = Field(default=Decimal("50.00"), gt=0, max_digits=12, decimal_places=2)
    due_day: int = Field(default=28, ge=1, le=31)
    grace_days: int = Field(default=15, ge=0, le=365)
    quorum_numerator: int = Field(default=2, ge=1, le=1000)
    quorum_denominator: int = Field(default=3, ge=1, le=1000)
    retention_months: int = Field(default=12, ge=1, le=120)
    reserve_percent: Decimal = Field(default=Decimal("30"), ge=0, le=100, decimal_places=2)
    reserve_cap_percent: Decimal = Field(default=Decimal("30"), ge=0, le=100, decimal_places=2)
    dual_limit: Decimal = Field(default=Decimal("50000"), gt=0, max_digits=14, decimal_places=2)
    settlement_wait_days: int = Field(default=0, ge=0, le=3650)
    renewal_notice_days: int = Field(default=30, ge=1, le=365)
    strict: bool = False
    review_access: bool = False
    identity_evidence: bool = False
    require_budget: bool = False
    guidance: dict[str, str] = Field(
        default_factory=lambda: {
            "Membership": "Verify identity and obtain a signed application.",
            "Variable contributions": "Document variations against the approved schedule.",
            "Exit": "Require a signed calculation of entitlement and deductions.",
            "Withdrawals": "Check the separate partial withdrawal setting.",
            "Surplus": "Reserve proposal only. Record an assembly decision before distribution.",
            "Spending": "Require evidence and an independent decision.",
            "Rent": "Review the signed lease before changing rent.",
            "Voting": "One eligible member, one vote. Retain the attendance register.",
            "Records": "Keep the signed voucher, bank reference and evidence together.",
            "Year end": "Calendar year for rehearsal. Confirm the actual reporting year.",
            "Construction": "Require an engineer certificate and review the retention date.",
        },
        max_length=30,
    )


async def lock(db, exclusive=False):
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(
            text(
                "SELECT pg_advisory_xact_lock(4172,1)"
                if exclusive
                else "SELECT pg_advisory_xact_lock_shared(4172,1)"
            )
        )


async def latest(db, kind):
    return await db.scalar(
        select(Control)
        .where(Control.kind == kind)
        .order_by(Control.created_at.desc(), Control.id.desc())
        .limit(1)
    )


async def rules(db):
    item = await latest(db, "policy")
    return Rules.model_validate(item.payload["rules"]) if item else Rules()


async def record(db, kind, author, payload, key=None, through=None):
    row = Control(
        kind=kind,
        key=key or str(uuid4()),
        through=through or today(),
        author=author,
        payload=payload,
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    await db.flush()
    await log_audit_event(
        db,
        user_id=author,
        action="CREATE",
        entity_type="Control",
        entity_id=row.id,
        new_values={"kind": kind, "key": row.key, "through": str(row.through)},
    )
    return row


async def closed_through(db):
    return await db.scalar(select(func.max(Control.through)).where(Control.kind == "close"))


async def check_open(db, when: date):
    await lock(db)
    cutoff = await closed_through(db)
    if cutoff and when <= cutoff:
        raise BusinessValidationError(
            f"Books closed through {cutoff}. Use a documented adjustment in an open period."
        )


async def reconciliation(db):
    # Fund projections track allocated cash. Capital expenditure is gross, contractor cash is net of retention.
    funds = list(await db.scalars(select(Fund).order_by(Fund.name)))
    projects = list(await db.scalars(select(Project).order_by(Project.name)))
    allocations = defaultdict(lambda: ZERO)
    categories = defaultdict(lambda: ZERO)
    spending = defaultdict(lambda: ZERO)
    by_project = {p.id: p.fund_id for p in projects}
    cols = [Account.code, JournalLine.fund_id, JournalLine.project_id]
    query = (
        select(*cols, func.sum(JournalLine.debit_amount - JournalLine.credit_amount))
        .select_from(JournalLine)
        .join(Account, Account.id == JournalLine.account_id)
        .group_by(*cols)
    )
    for code, fund, project, net in await db.execute(query):
        if code == "1050":
            spending[project] += net
        if code in ("2010", "4010", "4020"):
            categories[
                {"2010": "MEMBER_EQUITY", "4010": "OPERATING", "4020": "RENTAL_INCOME"}[code]
            ] -= net
        elif code in ("1050", "2040", "5010"):
            target = fund or by_project.get(project)
            if target:
                allocations[target] -= net
            else:
                categories["OPERATING" if code == "5010" else "PROJECT"] -= net
    for src, dest, amount in await db.execute(
        select(FundTransfer.source_fund_id, FundTransfer.destination_fund_id, FundTransfer.amount)
    ):
        allocations[src] -= amount
        allocations[dest] += amount
    output = []
    for f in funds:
        expected = allocations[f.id] + categories[f.fund_type]
        ambiguous = (
            sum(other.fund_type == f.fund_type for other in funds) > 1
            and categories[f.fund_type] != ZERO
        )
        output.append(
            FundReconciliationResponse(
                fund_id=f.id,
                fund_name=f.name,
                cached_balance=f.current_balance,
                ledger_balance=expected,
                variance=f.current_balance - expected,
                is_reconciled=not ambiguous and f.current_balance == expected,
            )
        )
    return output, [
        ProjectReconciliationResponse(
            project_id=p.id,
            project_name=p.name,
            cached_spent=p.spent,
            ledger_spent=spending[p.id],
            variance=p.spent - spending[p.id],
            is_reconciled=p.spent == spending[p.id],
        )
        for p in projects
    ]


async def finance_reviewer(db, actor):
    from app.models import User
    from app.core.exceptions import AuthorizationError

    await lock(db)
    if (await rules(db)).strict and (await db.get(User, actor)).role == "ADMIN":
        raise AuthorizationError("Strict mode requires a non-admin finance reviewer.")


async def require_signoff(db, actor, operation, target, amount, **fields):
    """Called before mutation. A pending request is the only write on the first attempt."""
    from fastapi import HTTPException
    from app.models import User

    await lock(db)
    policy = await rules(db)
    if not policy.strict:
        return
    if (await db.get(User, actor)).role == "ADMIN":
        raise BusinessValidationError("Use a finance account for this operation.")
    if amount < policy.dual_limit and operation not in ("Transfer", "Journal", "Reversal"):
        return
    version = await latest(db, "policy")
    detail = dict(
        operation=operation,
        target=str(target),
        amount=f"{amount:.2f}",
        date=str(today()),
        policy=str(version.id),
        **{k: str(v) for k, v in fields.items()},
    )
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(
            text("SELECT pg_advisory_xact_lock(4173,hashtext(:actor))"), {"actor": str(actor)}
        )
    requests = await db.scalars(
        select(Control)
        .where(Control.kind == "payment", Control.author == actor, Control.through == today())
        .order_by(Control.created_at.desc())
    )
    for request in requests:
        if request.payload != detail:
            continue
        decision = await db.scalar(select(Control).where(Control.key == f"decision/{request.id}"))
        if not decision:
            raise BusinessValidationError("Awaiting independent approval in Executive review.")
        if not decision.payload["accepted"]:
            raise BusinessValidationError("Payment declined. Review the terms with your treasurer.")
        if await db.scalar(select(Control.id).where(Control.key == f"used/{request.id}")):
            raise BusinessValidationError("This authorization has already been used.")
        await record(db, "used", actor, detail, f"used/{request.id}")
        return request.id
    # Keep request creation separate from any attempted financial transaction.
    await db.rollback()
    await lock(db)
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(
            text("SELECT pg_advisory_xact_lock(4173,hashtext(:actor))"), {"actor": str(actor)}
        )
    existing = await db.scalars(
        select(Control.payload).where(
            Control.kind == "payment", Control.author == actor, Control.through == today()
        )
    )
    if any(previous == detail for previous in existing):
        raise BusinessValidationError(
            "An identical request already exists. Refresh the decisions list."
        )
    await record(db, "payment", actor, detail)
    await db.commit()
    raise HTTPException(
        409,
        "Request saved. A second person must approve in Executive review. Then retry these exact terms today.",
    )


async def bind_signoff(db, actor, request_id, transaction_id):
    if request_id:
        await record(
            db, "authorization", actor, {"request": str(request_id)}, f"authorized/{transaction_id}"
        )
