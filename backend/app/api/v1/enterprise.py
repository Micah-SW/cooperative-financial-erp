"""Independent review of unallocated trade activity and planning records."""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, require_role
from app.core.enums import UserRole
from app.models import Account, BankAccount, Control, User
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.controls import check_open, lock, record, today
from app.services.drawer import reconcile_day
from app.services.ledger_service import ledger_service
from app.services.permissions import enforce
from app.services.trade import accepted, register, schedule, used

router = APIRouter()
session = Depends(get_db)
reader = Depends(
    require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.AUDITOR)
)
maker = Depends(require_role(UserRole.OFFICER))
checker = Depends(require_role(UserRole.TREASURER))


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal[
        "Bill",
        "Invoice",
        "Asset",
        "Settlement",
        "Reversal",
        "Depreciation",
        "Retirement",
        "Budget",
        "Revision",
        "Commitment",
        "Subscription",
        "Decision",
        "Branch",
        "Department",
        "Opening",
    ]
    party: str | None = Field(default=None, min_length=2, max_length=100)
    expected: Decimal | None = Field(default=None, max_digits=15, decimal_places=2)
    alternative: str | None = Field(default=None, min_length=3, max_length=180)
    alternative_impact: Decimal | None = Field(default=None, max_digits=15, decimal_places=2)
    rationale: str | None = Field(default=None, min_length=5, max_length=300)
    version: UUID | None = None
    reference: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._/-]{1,59}$")
    description: str = Field(min_length=3, max_length=200)
    amount: Decimal = Field(default=Decimal(0), ge=0, max_digits=14, decimal_places=2)
    effective: date
    due: date | None = None
    parent: UUID | None = None
    bank: UUID | None = None
    months: int = Field(default=1, ge=1, le=600)
    residual: Decimal = Field(default=Decimal(0), ge=0, max_digits=14, decimal_places=2)


class Decision(BaseModel):
    approve: bool
    reason: str = Field(min_length=3, max_length=240)


chart = {
    "1020": ("Trade receivables", "ASSET", "DEBIT"),
    "1060": ("Equipment at cost", "ASSET", "DEBIT"),
    "1065": ("Accumulated depreciation", "ASSET", "CREDIT"),
    "2020": ("Trade payables", "LIABILITY", "CREDIT"),
    "4030": ("Trade income", "REVENUE", "CREDIT"),
    "5020": ("Trade costs", "EXPENSE", "DEBIT"),
    "5040": ("Equipment retirement loss", "EXPENSE", "DEBIT"),
    "5030": ("Depreciation", "EXPENSE", "DEBIT"),
}
pairs = {
    "Bill": ("5020", "2020"),
    "Invoice": ("1020", "4030"),
    "Asset": ("1060", "2020"),
    "Depreciation": ("5030", "1065"),
    "Opening": ("1010", "3090"),
    "Retirement": ("1065", "1060", "5040"),
}


def ensure(ok, message):
    if not ok:
        raise HTTPException(409, message)


async def validate(db, p, rows):
    ensure(
        p.effective <= today() or p.kind in ("Budget", "Commitment", "Subscription", "Decision"),
        "Future posting date",
    )
    ensure(not p.party or p.kind in ("Bill", "Asset", "Subscription", "Invoice"), "Unexpected trading party")
    business_case = [p.expected, p.alternative, p.alternative_impact, p.rationale]
    if any(v is not None for v in business_case):
        ensure(p.kind == "Decision" and all(v is not None for v in business_case),
               "Provide a complete decision comparison")
    ensure(not p.due or p.due >= p.effective, "Due before effective date")
    ensure(
        p.amount > 0 or p.kind in ("Decision", "Branch", "Department", "Revision"), "Enter a positive amount"
    )
    ensure(
        (p.bank is not None) == (p.kind in ("Opening", "Settlement")),
        "Choose a bank for cash movements only",
    )
    if p.bank:
        bank = await db.get(BankAccount, p.bank)
        ensure(bank and bank.is_active, "Inactive bank")
    if p.kind == "Opening":
        from app.models import JournalEntry

        ensure(
            not await db.scalar(select(JournalEntry.id).limit(1)),
            "Opening cash requires empty books",
        )
    if p.kind in ("Bill", "Asset", "Invoice", "Budget", "Decision"):
        ensure(p.due, "Due date required")
    if p.kind == "Asset":
        ensure(p.amount - p.residual >= Decimal(".01") * p.months, "Insufficient depreciable value")
    if p.kind in pairs or p.kind == "Settlement":
        await check_open(db, p.effective)
    links = {
        "Reversal": ["Bill", "Invoice", "Asset", "Settlement"],
        "Settlement": ["Invoice", "Bill", "Asset"],
        "Depreciation": ["Asset"],
        "Retirement": ["Asset"],
        "Department": ["Branch"],
        "Revision": ["Budget"],
        "Commitment": ["Budget"],
        "Subscription": ["Budget"],
        "Bill": ["Subscription", "Commitment", "Budget"],
        "Asset": ["Budget", "Commitment"],
        "Budget": ["Department", "Branch"],
    }
    from app.services.controls import rules

    if (
        p.kind in ("Bill", "Asset", "Commitment", "Subscription")
        and (await rules(db)).require_budget
    ):
        ensure(p.parent, "An approved budget or budgeted commitment is required")
        ancestor = rows.get(str(p.parent))
        while ancestor and ancestor["kind"] != "Budget":
            ancestor = rows.get(ancestor["parent"])
        ensure(
            ancestor and ancestor["effective"] <= str(p.effective) <= ancestor["due"],
            "Outside approved budget",
        )
    ensure((p.kind == "Revision") == (p.version is not None), "Supply the current budget version only for revisions")
    if not p.parent:
        ensure(
            p.kind not in ("Revision", "Settlement", "Depreciation", "Department", "Reversal", "Retirement"),
            "Select an approved source",
        )
        return
    x = rows.get(str(p.parent))
    ensure(
        x and x in accepted(rows) and x["kind"] in links.get(p.kind, []),
        "Invalid or unapproved source",
    )
    ensure(str(p.effective) >= x["effective"], "Predates source")
    if p.kind == "Revision":
        ensure(x["version"] == str(p.version), "Budget changed. Submit a fresh revision.")
        ensure(str(p.effective) <= x["due"] and str(today()) <= x["due"], "Budget window ended")
        ensure(str(p.effective) == str(today()) and not p.due, "Use today's date for a revision")
        ensure(p.amount != Decimal(x["cap"]), "Enter a different ceiling")
        ensure(p.amount >= used(rows, x, ["Commitment", "Bill", "Asset"]), "Below reserved amount")
        return
    if p.kind == "Retirement":
        ensure(p.amount == Decimal(x["amount"]), "Confirm the original equipment cost")
        ensure(not any(r["kind"] == "Retirement" and (r["review"] or {}).get("approve")
                       for r in rows.tree[x["id"]]), "Equipment already retired")
        ensure(not any(r["kind"] == "Depreciation" and
                       (not r["review"] or (r["review"]["approve"] and r["effective"] > str(p.effective)))
                       for r in rows.tree[x["id"]]), "Resolve pending or later depreciation first")
        nxt = schedule(rows,x)
        ensure(not nxt or nxt["effective"] >= str(p.effective), "Post earlier depreciation first")
        ensure(p.residual == used(rows,x,["Depreciation"]), "Check accumulated depreciation")
        return
    if p.kind == "Reversal":
        from app.services.trade import approved_children

        ensure(
            p.amount == Decimal(x["amount"]) and p.effective == today(),
            "Reverse the full original amount on the current day",
        )
        ensure(
            not approved_children(rows, x),
            "Reverse linked settlements first. Depreciated assets require a separate disposal review",
        )
        if x["parent"] and rows[x["parent"]]["kind"] == "Subscription":
            ensure(not any(r["kind"]=="Bill" and not r.get("reversed") and
                       (not r["review"] or r["review"]["approve"]) and r["effective"]>x["effective"]
                       for r in rows.tree[x["parent"]]), "Correct later installments first")
            await check_open(db,date.fromisoformat(x["effective"]))
        await check_open(db, today())
        return
    if x["kind"] == "Subscription":
        ensure(p.party == x.get("party"), "Supplier differs from subscription")
    if p.kind == "Depreciation" or x["kind"] == "Subscription":
        next_item = schedule(rows, x)
        ensure(
            next_item
            and next_item["effective"] == str(p.effective)
            and Decimal(next_item["amount"]) == p.amount,
            "Schedule changed",
        )
    elif x["kind"] in ("Budget", "Commitment") or p.kind == "Settlement":
        if x["kind"] == "Budget":
            ensure(str(p.effective) <= x["due"], "Outside budget window")
        kinds = ["Settlement"] if p.kind == "Settlement" else ["Commitment", "Bill", "Asset"]
        amount = p.amount * p.months if p.kind == "Subscription" else p.amount
        if p.kind == "Subscription":
            from app.services.trade import month

            from calendar import monthrange
            year, m = divmod(month(p.effective) + p.months - 1, 12)
            final = date(year, m+1, min(p.effective.day, monthrange(year, m+1)[1]))
            ensure(final <= date.fromisoformat(x["due"]), "Subscription exceeds budget period")
        ensure(used(rows, x, kinds) + amount <= Decimal(x.get("cap",x["amount"])), "Exceeds available amount")


@router.get("")
async def state(db: AsyncSession = session, user: User = reader):
    rows = await register(db)
    agenda = []
    for x in accepted(rows):
        if x["kind"] == "Asset":
            x["accumulated"] = str(used(rows,x,["Depreciation"]))
            x["retired"] = any(r["kind"]=="Retirement" and (r["review"] or {}).get("approve")
                               for r in rows.tree[x["id"]])
            x["carrying"] = "0" if x["retired"] else str(Decimal(x["amount"])-Decimal(x["accumulated"]))
        if x["kind"] in ("Subscription", "Asset"):
            nxt = schedule(rows, x)
            if (
                nxt
                and nxt["effective"] <= str(today())
                and not any(
                    not r["review"] and r["kind"] == nxt["kind"] and r["parent"] == x["id"]
                    for r in rows.tree[x["id"]]
                )
            ):
                agenda.append(nxt)
        if x["kind"] in ("Bill", "Asset", "Invoice", "Budget", "Commitment"):
            x["remaining"] = str(
                Decimal(x.get("cap",x["amount"]))
                - used(
                    rows,
                    x,
                    ["Settlement"]
                    if x["kind"] in ("Bill", "Asset", "Invoice")
                    else ["Commitment", "Bill", "Asset"],
                )
            )
    banks = await db.scalars(select(BankAccount).where(BankAccount.is_active))
    return {
        "rows": list(rows.values()),
        "agenda": agenda,
        "banks": [
            {"id": str(b.id), "label": b.bank_name + " · " + b.account_number[-4:]} for b in banks
        ],
        "today": str(today()),
    }


@router.post("")
async def propose(p: Proposal, db: AsyncSession = session, user: User = maker):
    await lock(db, exclusive=True)
    await enforce(db, user.id, "trade.submit")
    rows = await register(db)
    ensure(
        not any(
            x["reference"].upper() == p.reference.upper()
            and (not x["review"] or x["review"]["approve"])
            for x in rows.values()
        ),
        "Reference already used",
    )
    await validate(db, p, rows)
    row = await record(db, "trade", user.id, p.model_dump(mode="json"))
    key = str(row.id)
    await db.commit()
    return {"id": key}


@router.post("/review/{item}")
async def review(item: UUID, d: Decision, db: AsyncSession = session, user: User = checker):
    await lock(db, exclusive=True)
    await enforce(db, user.id, "trade.review")
    receipt = await review_in_transaction(db, item, d, user)
    await db.commit()
    return receipt


async def review_in_transaction(db, item, d, user):
    """Caller holds the exclusive control lock and commits the entire batch."""
    rows = await register(db)
    x = rows.get(str(item))
    ensure(
        x and not x["review"] and x["author"] != str(user.id),
        "Independent decision required on a pending item",
    )
    ensure(d.reason.strip(), "Document the decision")
    p = Proposal.model_validate({k: x[k] for k in Proposal.model_fields if k in x})
    receipt = dict(id=str(item), reviewer=str(user.id), **d.model_dump())
    if d.approve:
        await enforce(db, x["author"], "trade.submit")
        await validate(db, p, rows)
        pair = pairs.get(p.kind)
        if p.kind == "Settlement":
            pair = (
                ("1010", "1020") if rows[str(p.parent)]["kind"] == "Invoice" else ("2020", "1010")
            )
        if p.kind == "Reversal":
            original = UUID(rows[str(p.parent)]["review"]["entry"])
            entry = await ledger_service.reverse_journal_entry(
                db,
                original_entry_id=original,
                reason=p.description,
                reversed_by=user.id,
                idempotency_key="trade-" + str(item),
            )
            receipt["entry"] = str(entry.id)
        if pair:
            for code in pair:
                if code in chart:
                    name, t, n = chart[code]
                    a = await db.scalar(select(Account).where(Account.code == code))
                    if a:
                        ensure(
                            (a.account_type, a.normal_balance, a.name) == (t, n, name)
                            and a.is_active,
                            "Chart conflict on " + code,
                        )
                    else:
                        db.add(Account(code=code, name=name, account_type=t, normal_balance=n))
            await db.flush()
            lines = [
                JournalLineInput(
                    account_code=c,
                    bank_account_id=p.bank if c == "1010" else None,
                    **{side: p.amount},
                )
                for c, side in zip(pair, ("debit", "credit"))
            ]
            if p.kind == "Retirement":
                lines = [JournalLineInput(account_code="1060", credit=p.amount)]
                if p.residual:
                    lines.append(JournalLineInput(account_code="1065", debit=p.residual))
                if p.amount > p.residual:
                    lines.append(JournalLineInput(account_code="5040", debit=p.amount-p.residual))
            entry = await ledger_service.post_journal_entry(
                db,
                data=JournalEntryCreate(
                    entry_date=p.effective,
                    entry_type="OPENING_BALANCE" if p.kind == "Opening" else "STANDARD",
                    reference_type="TRADE",
                    reference_id=item,
                    description=f"{p.kind} {p.reference} · {p.description}",
                    lines=lines,
                    idempotency_key="trade-" + str(item),
                ),
                user_id=user.id,
            )
            receipt["entry"] = str(entry.id)
    await record(db, "trade-review", user.id, receipt, key="trade-review:" + str(item))
    return receipt


drawer_reader = Depends(require_role(UserRole.CASHIER, UserRole.TREASURER, UserRole.AUDITOR))


class Cash(BaseModel):
    kind: Literal["Float", "Received", "Paid", "Count"]
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    reference: str = Field(pattern=r"^[A-Za-z0-9.-]{2,60}$")


@router.get("/drawer")
async def drawer(db: AsyncSession = session, user: User = drawer_reader, day: date | None = None):
    day = day or today()
    q = (
        select(Control)
        .where(Control.kind == "drawer", Control.through == day)
        .order_by(Control.created_at.desc())
    )
    if user.role == "CASHIER":
        q = q.where(Control.author == user.id)
    reviews = {} if user.role == "CASHIER" else await reconcile_day(db, day, user.id)
    return [
        dict(
            **x.payload,
            id=str(x.id),
            day=str(x.through),
            cashier=str(x.author),
            review=reviews.get(str(x.id)),
        )
        for x in await db.scalars(q)
    ]


class DrawerReview(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["match", "release"]
    line: UUID
    reason: str = Field(min_length=5, max_length=300)
    previous: UUID | None = None
    additional_lines: list[UUID] = Field(default_factory=list, max_length=49)
    additional_movements: dict[UUID, UUID | None] = Field(default_factory=dict, max_length=49)


@router.post("/drawer/{movement}/review")
async def review_cash(
    movement: UUID, body: DrawerReview, db: AsyncSession = session, user: User = checker
):
    await lock(db, exclusive=True)
    await enforce(db, user.id, "cash.review")
    row = await db.get(Control, movement)
    ensure(
        row is not None and row.kind == "drawer" and row.author != user.id,
        "Select another cashier's movement",
    )
    await check_open(db, row.through)
    key = str(movement)
    reviews = await reconcile_day(db, row.through, user.id)
    review = reviews.get(key)
    ensure(review, "Only receipts and payments can be matched")
    last = review["history"][-1] if review["history"] else {}
    ensure(
        last.get("id") == (str(body.previous) if body.previous else None),
        "Review changed. Refresh the drawer.",
    )
    if body.action == "match":
        ensure(movement not in body.additional_movements, "Repeated movement")
        movements = {movement: body.previous, **body.additional_movements}
        lines = [str(body.line), *map(str, body.additional_lines)]
        ensure(len(set(lines)) == len(lines), "Repeated line")
        pool = {c["line"]: c for c in next(iter(reviews.values())).get("available", [])}
        ensure(all(line in pool for line in lines), "Choose available independent cash lines")
        amounts = [Decimal(pool[line]["amount"]) for line in lines]
        journals = [pool[line]["journal"] for line in lines]
        total = Decimal(0)
        for mid, previous in movements.items():
            item = reviews.get(str(mid))
            ensure(item and item["status"] == "Unmatched", "Choose counted, unmatched movements")
            history = item["history"]
            ensure(
                (history[-1]["id"] if history else None) == (str(previous) if previous else None),
                "Movement review changed",
            )
            other = await db.get(Control, mid)
            ensure(
                other.author == row.author and other.payload["kind"] == row.payload["kind"],
                "Group one cashier and one direction",
            )
            total += Decimal(other.payload["delta"])
        ensure(
            all(v * total > 0 for v in amounts) and sum(amounts) == total,
            "Cash lines must match the direction and combined total exactly",
        )
        ids = list(map(str, movements))
    else:
        ensure(
            last.get("action") == "match"
            and last["line"] == str(body.line)
            and not body.additional_lines
            and not body.additional_movements,
            "Select the current match to release",
        )
        ids = last.get("movements", [key])
        lines = last.get("lines", [last["line"]])
        journals = last.get("journals", [last["journal"]])
    for mid in ids:
        trail = reviews[mid]["history"]
        previous_id = trail[-1]["id"] if trail else None
        payload = {
            "action": body.action,
            "reason": body.reason,
            "movement": mid,
            "previous": previous_id,
            "journal": journals[0],
            "line": lines[0],
            "journals": journals,
            "lines": lines,
            "movements": ids,
        }
        event = await record(
            db,
            "drawer_review",
            user.id,
            payload,
            f"drawer-review:{mid}:{previous_id or 'first'}",
            row.through,
        )
        if mid == key:
            event_id = event.id
    await db.commit()
    return {"id": str(event_id)}


@router.post("/drawer")
async def cash(
    c: Cash, db: AsyncSession = session, user: User = Depends(require_role(UserRole.CASHIER))
):
    await lock(db, exclusive=True)
    await enforce(db, user.id, "cash.record")
    day = today()
    await check_open(db, day)
    ensure(c.kind not in ("Received", "Paid") or c.amount > 0, "Movement must be positive")
    rows = [
        x.payload
        for x in await db.scalars(
            select(Control).where(
                Control.kind == "drawer", Control.through == day, Control.author == user.id
            )
        )
    ]
    ensure(not any(r["kind"] == "Count" for r in rows), "Drawer already closed")
    ensure(bool(rows) != (c.kind == "Float"), "Start with one opening float")
    key = f"drawer:{day}:{user.id}:{c.reference.upper()}"
    ensure(
        not any(r["reference"].upper() == c.reference.upper() for r in rows),
        "Reference already used",
    )
    delta = -c.amount if c.kind == "Paid" else c.amount
    expected = sum((Decimal(r["delta"]) for r in rows), Decimal(0))
    ensure(c.kind == "Count" or expected + delta >= 0, "Negative drawer balance")
    payload = dict(
        **c.model_dump(mode="json"),
        delta=str(delta if c.kind != "Count" else 0),
        expected=str(expected if c.kind == "Count" else expected + delta),
        variance=str(c.amount - expected if c.kind == "Count" else 0),
    )
    await record(db, "drawer", user.id, payload, key, day)
    await db.commit()
    return payload


@router.get("/outlook")
async def outlook(db: AsyncSession = session, user: User = reader):
    from app.services.outlook import observe

    return await observe(db, await register(db))


@router.get("/history")
async def history(db: AsyncSession = session, user: User = reader):
    return [
        x.payload
        for x in await db.scalars(
            select(Control)
            .where(Control.kind == "outlook")
            .order_by(Control.through.desc())
            .limit(90)
        )
    ]


class Scenario(BaseModel):
    chance: int = Field(ge=0, le=100)
    extra: Decimal = Field(ge=0, decimal_places=2, max_digits=14)


@router.post("/stress")
async def stress_test(p: Scenario, db: AsyncSession = session, user: User = reader):
    from starlette.concurrency import run_in_threadpool

    from app.services.outlook import observe, stress

    view = await observe(db, await register(db))
    ensure(len(view["exposures"]) <= 5000, "Scenario exceeds interactive capacity")
    return await run_in_threadpool(stress, view, p.chance, p.extra)


@router.get("/sites")
async def sites_view(db: AsyncSession = session, user: User = reader):
    from app.services.outlook import sites

    return await sites(db)


inbox_reader = Depends(require_role(*list(UserRole)))
dispatch = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER))


class Task(BaseModel):
    queue: Literal[
        "Maintenance",
        "Lease",
        "Contract",
        "Membership",
        "Onboarding",
        "Access review",
        "Audit follow-up",
    ]
    recipient: UUID
    subject: str = Field(min_length=3, max_length=150)
    due: date


class Note(BaseModel):
    text: str = Field(min_length=3, max_length=400)


@router.get("/work")
async def work(db: AsyncSession = session, user: User = inbox_reader):
    staff = user.role in ("ADMIN", "OFFICER")
    q = select(Control).where(Control.kind == "assignment")
    if not staff:
        q = q.where(
            (Control.author == user.id) | (Control.payload["recipient"].as_string() == str(user.id))
        )
    tasks = list(await db.scalars(q.order_by(Control.created_at.desc())))
    keys = [str(x.id) for x in tasks]
    replies = {
        x.payload["task"]: x.payload["text"]
        for x in await db.scalars(
            select(Control).where(
                Control.kind == "reply", Control.payload["task"].as_string().in_(keys)
            )
        )
    }
    people = (
        [
            {"id": str(x.id), "name": x.full_name, "role": x.role}
            for x in await db.scalars(
                select(User).where(User.is_active, User.id != user.id).order_by(User.full_name)
            )
        ]
        if staff
        else []
    )
    return {
        "people": people,
        "tasks": [
            dict(
                **x.payload,
                id=str(x.id),
                mine=x.payload["recipient"] == str(user.id),
                reply=replies.get(str(x.id)),
            )
            for x in tasks
        ],
    }


@router.post("/work")
async def assign(p: Task, db: AsyncSession = session, user: User = dispatch):
    target = await db.get(User, p.recipient)
    ensure(
        target and target.is_active and target.id != user.id and p.due >= today(),
        "Choose an active colleague and a valid deadline",
    )
    ensure(p.queue != "Membership" or target.role == "MEMBER", "Choose a member")
    ensure(
        target.role != "MEMBER" or p.queue == "Membership",
        "Only membership requests may be sent to members",
    )
    ensure(p.queue != "Access review" or user.role == "ADMIN", "Administrator required")
    await record(
        db,
        "assignment",
        user.id,
        dict(**p.model_dump(mode="json"), sender=user.full_name, recipient_name=target.full_name),
    )
    await db.commit()
    return {"ok": True}


@router.post("/work/{item}")
async def respond(item: UUID, n: Note, db: AsyncSession = session, user: User = inbox_reader):
    await lock(db, exclusive=True)
    task = await db.get(Control, item)
    ensure(
        task and task.kind == "assignment" and task.payload["recipient"] == str(user.id),
        "No assignment",
    )
    key = "reply:" + str(item)
    ensure(not await db.scalar(select(Control.id).where(Control.key == key)), "Already answered")
    await record(db, "reply", user.id, {"task": str(item), "text": n.text}, key)
    await db.commit()
    return {"ok": True}


@router.get("/operations")
async def diagnostics(
    db: AsyncSession = session, user: User = Depends(require_role(UserRole.ADMIN, UserRole.AUDITOR))
):
    from sqlalchemy import func

    from app.models import Member
    from app.services.controls import latest

    health = {}
    for kind in ("board", "outlook", "close", "policy"):
        item = await latest(db, kind)
        health[kind] = str(item.through) if item else "No record"
    health["active_accounts_without_mfa"] = str(
        await db.scalar(select(func.count(User.id)).where(User.is_active, ~User.is_mfa_enabled))
    )
    health["missing_member_address"] = str(
        await db.scalar(
            select(func.count(Member.id)).where(func.coalesce(func.trim(Member.address), "") == "")
        )
    )
    return health
