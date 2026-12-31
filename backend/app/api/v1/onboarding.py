"""Reviewed cutover, access approval and exception ownership."""

import csv
import io
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.enterprise import (
    Decision,
    Proposal,
    checker,
    ensure,
    maker,
    reader,
    review_in_transaction,
    session,
)
from app.api.v1.enterprise import validate as validate_trade
from app.api.v1.reviews import owners
from app.core.dependencies import require_role
from app.core.enums import UserRole
from app.models import (
    BankAccount,
    BankStatementLine,
    Contribution,
    ContributionSchedule,
    Control,
    Member,
    RentalIncome,
    User,
)
from app.schemas.contribution import ContributionCreate
from app.services.contribution_service import contribution_service
from app.services.controls import check_open, latest, lock, record, rules, today
from app.services.cutover import historical_journals
from app.services.ledger_service import ledger_service
from app.services.permissions import CAPABILITIES, enforce, restrictions
from app.services.trade import register
from app.services.workflows import route_open, routes

router = APIRouter()
admin = Depends(require_role(UserRole.ADMIN))
CATEGORIES = [
    "decision",
    "inquiry",
    "identity",
    "rent",
    "repair",
    "held",
    "renew",
    "budget",
    "fund",
    "cost",
    "trade",
    "bank",
    "expense",
    "settlement",
    "approval",
    "close",
]


class Rule(BaseModel):
    category: str
    owner: UUID | None = None
    days: int = Field(ge=0, le=90)


@router.get("")
async def state(db: AsyncSession = session, user: User = reader):
    requests = []
    if user.role in ("ADMIN", "TREASURER", "AUDITOR"):
        decided = set(
            await db.scalars(select(Control.key).where(Control.kind == "access-decision"))
        )
        for x in await db.scalars(
            select(Control).where(Control.kind == "access-request", Control.through == today())
        ):
            if "access-decision/" + str(x.id) not in decided:
                requests.append(dict(**x.payload, id=x.id))
    batches = []
    decisions = {
        r.key: r.payload
        for r in await db.scalars(select(Control).where(Control.kind == "cutover-decision"))
    }
    reviewed = 0
    for x in await db.scalars(
        select(Control).where(Control.kind == "cutover").order_by(Control.created_at.desc())
    ):
        decision = decisions.get("cutover/" + str(x.id))
        if decision:
            reviewed += 1
            if reviewed > 30:
                continue
        batches.append(dict(id=x.id, **x.payload, decision=decision))
    permissions = []
    if user.role in ("ADMIN", "TREASURER", "AUDITOR"):
        disabled = await restrictions(db)
        for person in await db.scalars(
            select(User)
            .where(User.is_active.is_(True), User.role.in_(list(CAPABILITIES)))
            .order_by(User.username)
        ):
            for cap in CAPABILITIES[person.role]:
                permissions.append(
                    {
                        "target": str(person.id),
                        "username": person.username,
                        "capability": cap,
                        "restriction": disabled.get((str(person.id), cap)),
                    }
                )
    return {
        "guide": await setup_guide(db, batches),
        "permissions": permissions,
        "owners": await owners(db),
        "categories": CATEGORIES,
        "routes": await routes(db),
        "requests": requests,
        "review_access": (await rules(db)).review_access,
        "batches": batches,
    }


@router.post("/access/{i}")
async def access(i: UUID, d: Decision, db: AsyncSession = session, user: User = checker):
    await lock(db, exclusive=True)
    req = await db.get(Control, i)
    key = "access-decision/" + str(i)
    ensure(
        req
        and req.kind == "access-request"
        and req.author != user.id
        and req.payload["target"] != str(user.id)
        and req.through == today(),
        "Another reviewer is required",
    )
    ensure(not await db.scalar(select(Control.id).where(Control.key == key)), "Already decided")
    ensure(d.reason.strip(), "State the reason")
    await record(db, "access-decision", user.id, d.model_dump(), key)
    await db.commit()
    return {"ok": True}


@router.post("/route")
async def configure(p: Rule, db: AsyncSession = session, user: User = admin):
    ensure(
        p.category in CATEGORIES and (not p.owner or p.owner in await owners(db)),
        "Select a reviewer",
    )
    await lock(db, exclusive=True)
    await record(db, "route", user.id, p.model_dump(mode="json"))
    count = await route_open(db)
    await db.commit()
    return {"assigned": count}


class Import(BaseModel):
    mode: Literal["contribution", "journal", "Bill", "Invoice"] = "contribution"
    reference: str = Field(pattern=r"^[a-zA-Z0-9._-]{3,50}$")
    bank: UUID | None = None
    control_total: Decimal = Field(gt=0, decimal_places=2, max_digits=15)
    content: str = Field(min_length=10, max_length=50000)
    preview: bool = True


def parse(p):
    try:
        rows = list(csv.reader(io.StringIO(p.content.lstrip("\ufeff")), strict=True))
    except csv.Error as exc:
        raise HTTPException(422, "Invalid CSV") from exc
    if p.mode in ("Bill", "Invoice"):
        ensure(p.bank is None, "Unpaid items cannot move cash")
        ensure(
            rows and rows[0] in (["reference", "date", "due", "description", "amount", "budget"],
                                 ["reference", "date", "due", "description", "amount", "budget", "party"]),
            "Use the unpaid trade template",
        )
        ensure(
            1 < len(rows) <= 101 and all(len(r) == len(rows[0]) for r in rows[1:]),
            "Supply 1 to 100 unpaid items",
        )
        return [[s.strip() for s in r] for r in rows[1:]]
    ensure(p.bank, "Select a bank")
    if p.mode == "journal":
        ensure(
            rows and rows[0] == ["reference", "date", "description", "account", "debit", "credit"],
            "Use the historical journal template",
        )
        ensure(
            2 < len(rows) <= 101 and all(len(r) == 6 for r in rows[1:]),
            "Supply 2 to 100 journal lines",
        )
        return [[s.strip() for s in r] for r in rows[1:]]
    ensure(
        rows and rows[0] == ["member", "date", "refundable", "operating", "reference"],
        "Use the exact CSV header from the template",
    )
    ensure(
        1 < len(rows) <= 101 and all(len(r) == 5 for r in rows[1:]),
        "Supply 1 to 100 rows of five columns",
    )
    return [[s.strip() for s in r] for r in rows[1:]]


async def validate(db, rows, bank, total):
    account = await db.get(BankAccount, bank)
    ensure(account and account.is_active, "Select an active bank")
    refs = [r[4].upper() for r in rows]
    ensure(len(set(refs)) == len(rows), "Repeated bank reference in the batch")
    for model in (Contribution, BankStatementLine, RentalIncome):
        existing = await db.scalar(
            select(model.id).where(func.upper(model.bank_reference).in_(refs)).limit(1)
        )
        ensure(not existing, "Reference already exists in a payment or bank register")
    members = {
        x.member_number: x
        for x in await db.scalars(
            select(Member).where(
                Member.member_number.in_([r[0] for r in rows]), Member.status == "ACTIVE"
            )
        )
    }
    results = []
    for n, (member, day, a, b, ref) in enumerate(rows, 2):
        person = members.get(member)
        ensure(person, f"Row {n} requires an existing active member")
        try:
            when = date.fromisoformat(day)
            c = ContributionCreate(
                member_id=person.id,
                contribution_date=when,
                member_amount=a,
                operating_amount=b,
                bank_reference=ref,
                period_label=str(when)[:7],
            )
        except (ValueError, ValidationError) as exc:
            raise HTTPException(422, f"Invalid date, amount or reference on row {n}") from exc
        ensure(person.date_joined <= when <= today(), f"Row {n} falls outside membership history")
        results.append(c)
    await check_open(db, min(x.contribution_date for x in results))
    ensure(
        sum(x.member_amount + x.operating_amount for x in results) == total,
        "Control total does not match input",
    )
    return results


async def unpaid_items(db, mode, rows, total):
    book = await register(db)
    used = {
        x["reference"].upper() for x in book.values() if not x["review"] or x["review"]["approve"]
    }
    budgets = {
        x["reference"].upper(): x["id"]
        for x in book.values()
        if x["kind"] == "Budget" and (x["review"] or {}).get("approve")
    }
    items = []
    from app.services.trade import used as allocated
    pending = {}
    for n, (ref, day, due, description, amount, budget, *party) in enumerate(rows, 2):
        ensure(ref.upper() not in used, f"Duplicate trade reference on row {n}")
        used.add(ref.upper())
        ensure(
            not budget or (mode == "Bill" and budget.upper() in budgets),
            f"Unknown budget on row {n}",
        )
        try:
            item = Proposal(
                kind=mode,
                reference=ref,
                effective=date.fromisoformat(day),
                due=date.fromisoformat(due),
                description=description,
                amount=amount,
                parent=budgets.get(budget.upper()),
                party=(party[0] or None) if party else None,
            )
        except ValueError as exc:
            raise HTTPException(422, f"Invalid trade item on row {n}") from exc
        await validate_trade(db, item, book)
        if item.parent:
            key = str(item.parent)
            source = book[key]
            if key not in pending:
                pending[key] = allocated(book, source, ["Bill", "Asset", "Commitment"])
            pending[key] += item.amount
            ensure(pending[key] <= Decimal(source["cap"]), f"Batch exceeds budget on row {n}")
        items.append(item)
    ensure(sum(x.amount for x in items) == total, "Trade total does not match source")
    return items


@router.post("/history")
async def stage(p: Import, db: AsyncSession = session, user: User = maker):
    await lock(db, exclusive=True)
    await enforce(db, user.id, "history.submit")
    rows = parse(p)
    if p.mode in ("Bill", "Invoice"):
        await enforce(db, user.id, "trade.submit")
        await unpaid_items(db, p.mode, rows, p.control_total)
        items = []
    elif p.mode == "journal":
        await historical_journals(db, rows, p.bank, p.control_total)
        items = []
    else:
        items = await validate(db, rows, p.bank, p.control_total)
    payload = {
        "mode": p.mode,
        "bank": str(p.bank) if p.bank else None,
        "reference": p.reference,
        "rows": rows,
        "total": str(p.control_total),
        "members": [str(x.member_id) for x in items],
    }
    if not p.preview:
        key = "import/" + p.reference.upper()
        ensure(
            not await db.scalar(select(Control.id).where(Control.key == key)),
            "Batch reference already used",
        )
        await record(db, "cutover", user.id, payload, key)
        await db.commit()
    return {"count": len(rows), "total": str(p.control_total)}


@router.post("/history/{i}")
async def sign(i: UUID, d: Decision, db: AsyncSession = session, user: User = checker):
    await lock(db, exclusive=True)
    await enforce(db, user.id, "history.post")
    batch = await db.get(Control, i)
    key = "cutover/" + str(i)
    ensure(
        batch and batch.kind == "cutover" and batch.author != user.id and d.reason.strip(),
        "Independent review required",
    )
    ensure(
        not await db.scalar(select(Control.id).where(Control.key == key)), "Batch already decided"
    )
    entries = []
    if d.approve:
        x = batch.payload
        await enforce(db, batch.author, "history.submit")
        officer = await db.get(User, batch.author)
        ensure(
            officer.is_active and officer.role == "OFFICER", "Originating officer no longer active"
        )
        if x.get("mode") in ("Bill", "Invoice"):
            await enforce(db, user.id, "trade.review")
            trades = await unpaid_items(db, x["mode"], x["rows"], Decimal(x["total"]))
            for item in trades:
                proposed = await record(db, "trade", batch.author, item.model_dump(mode="json"))
                receipt = await review_in_transaction(db, proposed.id, d, user)
                entries.append(receipt["entry"])
        elif x.get("mode") == "journal":
            journals = await historical_journals(
                db, x["rows"], UUID(x["bank"]), Decimal(x["total"])
            )
            for journal in journals:
                journal.reference_id = batch.id
                posted = await ledger_service.post_journal_entry(db, journal, user_id=batch.author)
                entries.append(str(posted.id))
        else:
            items = await validate(db, x["rows"], UUID(x["bank"]), Decimal(x["total"]))
            ensure([str(v.member_id) for v in items] == x["members"], "Member mapping changed")
            for v in items:
                c = await contribution_service.record_contribution(db, v, batch.author)
                c.bank_account_id = UUID(x["bank"])
                c.schedule_id = await db.scalar(
                    select(ContributionSchedule.id)
                    .where(
                        ContributionSchedule.period_start_date <= v.contribution_date,
                        ContributionSchedule.period_end_date >= v.contribution_date,
                    )
                    .order_by(ContributionSchedule.period_start_date.desc())
                    .limit(1)
                )
                await contribution_service.verify_contribution(
                    db, c.id, user.id, "History batch " + x["reference"]
                )
                entries.append(str(c.journal_entry_id))
    await record(db, "cutover-decision", user.id, dict(**d.model_dump(), entries=entries), key)
    await db.commit()
    return {"posted": len(entries)}


@router.get("/duplicates")
async def duplicates(db: AsyncSession = session,
                     user: User = Depends(require_role(UserRole.ADMIN, UserRole.AUDITOR))):
    from app.services.workflows import duplicate_groups
    return {"groups": await duplicate_groups(db)}


@router.get("/health")
async def diagnostics(
    db: AsyncSession = session, user: User = Depends(require_role(UserRole.ADMIN, UserRole.AUDITOR))
):
    import os

    from app.models import AuditLog, JournalEntry
    from app.services.workflows import assurance

    result = await assurance(db)
    await db.commit()
    events = []
    for kind in (
        "outlook",
        "board",
        "assurance",
        "alert_sent",
        "alert_failed",
        "routed",
        "cutover-decision",
        "close",
        "policy",
    ):
        row = await latest(db, kind)
        events.append([kind, row.created_at.isoformat() if row else None])
    from datetime import datetime, UTC
    cycles = []
    for cycle in await db.scalars(select(Control).where(Control.kind == "worker-cycle")
                                  .order_by(Control.created_at.desc()).limit(8)):
        finished = cycle.created_at
        if not finished.tzinfo:
            finished = finished.replace(tzinfo=UTC)
        cycles.append(dict(**cycle.payload, finished=finished.isoformat(),
                           stale=(datetime.now(UTC)-finished).total_seconds() > 2100))
    return {
        "cycles": cycles,
        "assurance": result,
        "alerts_enabled": bool(os.getenv("ERP_ALERT_URL")),
        "events": events,
        "database": db.get_bind().dialect.name,
        "journals": await db.scalar(select(func.count(JournalEntry.id))),
        "audit": await db.scalar(select(func.count(AuditLog.id))),
    }


member = Depends(require_role(UserRole.MEMBER))


class Inquiry(BaseModel):
    kind: str = Field(
        pattern=r"^(Payment dispute|Profile correction|Membership application|Statement request|Exit inquiry)$"
    )
    message: str = Field(min_length=5, max_length=400)


@router.post("/inquiry")
async def submit(p: Inquiry, db: AsyncSession = session, user: User = member):
    ensure(user.member_id and p.message.strip(), "Linked member required")
    await lock(db, exclusive=True)
    items = await db.scalars(
        select(Control).where(
            Control.kind == "inquiry", Control.author == user.id, Control.through == today()
        )
    )
    ensure(not any(r.payload["kind"] == p.kind for r in items), "Already submitted today")
    await record(db, "inquiry", user.id, dict(**p.model_dump(), member=str(user.member_id)))
    await db.commit()
    return {"ok": True}


@router.get("/inquiry")
async def inquiries(
    db: AsyncSession = session,
    user: User = Depends(require_role(UserRole.MEMBER, UserRole.OFFICER, UserRole.ADMIN)),
):
    from app.models import DocumentVault
    from app.services.arrears_service import arrears_service

    q = select(Control).where(Control.kind == "inquiry")
    data = {}
    if user.role == "MEMBER":
        ensure(user.member_id, "Account has no linked member")
        q = q.where(
            Control.author == user.id, Control.payload["member"].as_string() == str(user.member_id)
        )
        r = await arrears_service.calculate_member_arrears(db, user.member_id, today())
        data = {
            "arrears": str(r.total_arrears),
            "cycles": r.overdue_cycles_count,
            "member": str(user.member_id),
            "documents": list(
                await db.scalars(
                    select(DocumentVault.filename).where(
                        DocumentVault.entity_type == "MEMBER_KYC",
                        DocumentVault.entity_id == user.member_id,
                    )
                )
            ),
        }
    items = list(await db.scalars(q.order_by(Control.created_at.desc()).limit(200)))
    answers = {
        r.key: r.payload["reason"]
        for r in await db.scalars(
            select(Control).where(Control.key.in_(["response/" + str(x.id) for x in items]))
        )
    }
    return dict(
        **data,
        items=[
            dict(**x.payload, id=x.id, date=x.through, reply=answers.get("response/" + str(x.id)))
            for x in items
        ],
    )


class ResponseNote(BaseModel):
    reason: str = Field(min_length=5, max_length=400)


@router.post("/inquiry/{i}")
async def respond(
    i: UUID,
    p: ResponseNote,
    db: AsyncSession = session,
    user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER)),
):
    await lock(db, exclusive=True)
    x = await db.get(Control, i)
    key = "response/" + str(i)
    ensure(
        x
        and x.kind == "inquiry"
        and not await db.scalar(select(Control.id).where(Control.key == key)),
        "Request closed or unavailable",
    )
    await record(db, "response", user.id, p.model_dump(), key)
    await db.commit()
    return {"ok": True}


class Outcome(BaseModel):
    result: str = Field(min_length=4, max_length=300)
    actual: Decimal = Field(max_digits=15, decimal_places=2)


@router.post("/result/{i}")
async def outcome(i: UUID, p: Outcome, db: AsyncSession = session, user: User = checker):
    from app.services.trade import accepted, register

    await lock(db, exclusive=True)
    rows = await register(db)
    x = rows.get(str(i))
    key = "result/" + str(i)
    ensure(
        x
        and x in accepted(rows)
        and x["kind"] == "Decision"
        and x["effective"] <= str(today())
        and len(p.result.strip()) >= 4
        and not await db.scalar(select(Control.id).where(Control.key == key)),
        "Select an open decision",
    )
    await record(db, "result", user.id, dict(**p.model_dump(mode="json"), decision=str(i)), key)
    await db.commit()
    return {"ok": True}


@router.get("/structure")
async def structure(db: AsyncSession = session, user: User = reader):
    from app.services.trade import accepted, register, used

    rows = await register(db)
    valid = accepted(rows)
    outcomes = {
        x.payload["decision"]: x.payload
        for x in await db.scalars(select(Control).where(Control.kind == "result"))
    }
    units = []
    decisions = []
    for x in valid:
        if x["kind"] == "Decision":
            result = outcomes.get(x["id"])
            comparison = None
            if x.get("expected") is not None:
                expected = Decimal(x["expected"])
                comparison = dict(expected=str(expected), alternative=x["alternative"],
                    alternative_impact=x["alternative_impact"], rationale=x["rationale"],
                    advantage=str(expected-Decimal(x["alternative_impact"])),
                    variance=str(Decimal(result["actual"])-expected) if result else None)
            decisions.append(
                {
                    "id": x["id"],
                    "title": x["description"],
                    "due": x["due"],
                    "result": result, "comparison": comparison,
                }
            )
        if x["kind"] not in ("Department", "Branch"):
            continue
        children = {x["id"]} | {
            y["id"] for y in valid if y["kind"] == "Department" and y["parent"] == x["id"]
        }
        budgets = [
            b
            for b in valid
            if b["kind"] == "Budget"
            and b["parent"] in children
            and b["effective"] <= str(today()) <= b["due"]
        ]
        capacity = sum((Decimal(b["cap"]) for b in budgets), Decimal(0))
        allocated = sum(
            (used(rows, b, ["Commitment", "Bill", "Asset"]) for b in budgets), Decimal(0)
        )
        units.append(
            {
                "id": x["id"],
                "parent": x["parent"],
                "kind": x["kind"],
                "name": x["description"],
                "budget": str(capacity),
                "reserved": str(allocated),
                "available": str(capacity - allocated),
            }
        )
    people, posts = await staff_directory(db)
    return {"units": units, "decisions": decisions, "staff": [
        dict(person=k, name=v, position=posts.get(k)) for k,v in people.items()
    ]}


class Restriction(BaseModel):
    target: UUID
    capability: str
    action: Literal["restrict", "request", "restore"]
    reason: str = Field(min_length=5, max_length=240)
    previous: UUID | None = None


@router.post("/permission")
async def permission(
    p: Restriction,
    db: AsyncSession = session,
    user: User = Depends(require_role(UserRole.ADMIN, UserRole.TREASURER)),
):
    await lock(db, exclusive=True)
    person = await db.get(User, p.target)
    ensure(
        person and person.is_active and p.capability in CAPABILITIES.get(person.role, []),
        "Choose an action within the active role",
    )
    ensure(
        person.id != user.id and len(p.reason.strip()) >= 5,
        "Independent action and evidence required",
    )
    current = (await restrictions(db)).get((str(person.id), p.capability))
    ensure(
        (current["id"] if current else None) == (str(p.previous) if p.previous else None),
        "Permission changed. Refresh first.",
    )
    if p.action == "restore":
        ensure(
            current and current["action"] == "request" and current["author"] != str(user.id),
            "A separate reviewer must confirm restoration",
        )
        requester = await db.get(User, UUID(current["author"]))
        ensure(
            requester.is_active and requester.role == "ADMIN",
            "Requesting administrator no longer active",
        )
    else:
        if user.role != "ADMIN":
            raise HTTPException(403, "An administrator must initiate changes")
        ensure(p.action == "restrict" or current, "Action is already available")
    payload = p.model_dump(mode="json")
    if current:
        payload["restriction_reason"] = (
            current.get("restriction_reason", current["reason"])
            if p.action == "request"
            else current["reason"]
        )
    await record(db, "restriction", user.id, payload)
    await db.commit()
    return {"saved": True}


GATES = ("Accounting tie-out", "Business rules", "Independent security review",
         "Target host recovery", "Parallel close", "Operational acceptance")
release_reader = Depends(require_role(UserRole.ADMIN, UserRole.AUDITOR))


class Evidence(BaseModel):
    gate: str
    action: Literal["Submit", "Accept", "Return", "Withdraw"]
    reference: str = Field(min_length=4, max_length=240, pattern=r"^\S.*\S$")
    previous: str = Field(max_length=36, default="")


def release_filter(release):
    import re

    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{2,63}", release):
        raise HTTPException(422, "Use a unique release identifier of 3 to 64 letters, digits, dots, underscores or hyphens.")
    return (Control.kind == "release-review", Control.payload["release"].as_string() == release)


@router.get("/release/{release}")
async def release_status(release: str, db: AsyncSession = session, user: User = release_reader):
    gates = {name: [] for name in GATES}
    for row in await db.scalars(select(Control).where(*release_filter(release))
                                .order_by(Control.created_at.desc(), Control.id.desc())):
        gates[row.payload["gate"]].append(dict(**row.payload, id=str(row.id),
                                               actor=str(row.author), at=row.created_at.isoformat()))
    return {"gates": gates, "submitter": user.role == "ADMIN"}


@router.post("/release/{release}")
async def submit_evidence(release: str, p: Evidence, db: AsyncSession = session, user: User = release_reader):
    if p.gate not in GATES:
        raise HTTPException(422, "Unknown release check")
    if (p.action in ("Submit", "Withdraw")) != (user.role == "ADMIN"):
        raise HTTPException(403, "Administrators submit evidence and auditors review it")
    await lock(db, exclusive=True)
    last = await db.scalar(select(Control).where(*release_filter(release),
                           Control.payload["gate"].as_string() == p.gate)
                           .order_by(Control.created_at.desc(), Control.id.desc()).limit(1))
    if p.previous != (str(last.id) if last else ""):
        raise HTTPException(409, "Evidence has changed. Reload the review.")
    state = last.payload["action"] if last else None
    if p.action in ("Accept", "Return") and last and last.author == user.id:
        raise HTTPException(403, "A second person must review evidence")
    allowed = {"Submit": ("Accept", "Return", "Withdraw"), "Accept": ("Withdraw",)}
    if p.action not in allowed.get(state, ("Submit",)):
        raise HTTPException(409, "Invalid evidence transition")
    if p.gate == GATES[-1] and p.action in ("Submit", "Accept"):
        checks = (await release_status(release, db, user))["gates"]
        if any(not checks[k] or checks[k][0]["action"] != "Accept" for k in GATES[:-1]):
            raise HTTPException(409, "Complete all prior checks first")
    await record(db, "release-review", user.id, dict(release=release, **p.model_dump()))
    if p.action == "Withdraw" and p.gate != GATES[-1]:
        final = (await release_status(release, db, user))["gates"][GATES[-1]]
        if final and final[0]["action"] in ("Submit", "Accept"):
            await record(db, "release-review", user.id, dict(release=release, gate=GATES[-1],
                         previous=final[0]["id"], action="Withdraw", reference="Dependency withdrawn - " + p.gate))
    await db.commit()
    return {"recorded": True}


class ReportingLine(BaseModel):
    person: UUID
    unit: UUID
    title: str = Field(min_length=2, max_length=90)
    manager: str = Field(default="", max_length=36)
    previous: str = Field(default="", max_length=36)


async def staff_directory(db):
    people = {str(x.id): x.username for x in await db.scalars(
        select(User).where(User.is_active.is_(True), User.role != "MEMBER").order_by(User.username)
    )}
    posts = {}
    for row in await db.scalars(select(Control).where(Control.kind == "position")
                                .order_by(Control.created_at.desc(), Control.id.desc())):
        posts.setdefault(row.payload["person"], dict(**row.payload, id=str(row.id)))
    return people, posts


@router.post("/position")
async def set_position(p: ReportingLine, db: AsyncSession = session,
                       user: User = Depends(require_role(UserRole.ADMIN))):
    from app.services.trade import accepted, register

    await lock(db, exclusive=True)
    people, posts = await staff_directory(db)
    person = str(p.person)
    ensure(person in people and len(p.title.strip()) >= 2, "Select active staff and a title")
    ensure(posts.get(person, {}).get("id", "") == p.previous, "Directory changed. Refresh and retry.")
    ensure(any(u["kind"] in ("Department", "Branch") and u["id"] == str(p.unit)
               for u in accepted(await register(db))), "Select an approved unit")
    seen = {person}
    parent = p.manager
    while parent:
        ensure(parent not in seen, "Reporting relationships cannot form a cycle")
        ensure(parent in people and parent in posts, "Assign the supervisor a position first")
        seen.add(parent)
        parent = posts[parent]["manager"]
    row = await record(db, "position", user.id, p.model_dump(mode="json"))
    key = str(row.id)
    await db.commit()
    return {"id": key}


class OrganizationProfile(BaseModel):
    legal_name: str = Field(min_length=3, max_length=120)
    legal_form: str = Field(min_length=3, max_length=80)
    registration: str = Field(min_length=3, max_length=60)
    fiscal_start: date
    previous: str = Field(default="", max_length=36)


@router.post("/profile")
async def save_profile(p: OrganizationProfile, db: AsyncSession = session, user: User = admin):
    ensure(all(len(v.strip()) >= 3 for v in (p.legal_name, p.legal_form, p.registration)),
           "Provide legal name, legal form and registration reference")
    await lock(db, exclusive=True)
    prior = await latest(db, "org-profile")
    ensure(p.previous == (str(prior.id) if prior else ""), "Organization profile changed. Reload first.")
    await record(db, "org-profile", user.id, p.model_dump(mode="json"))
    await db.commit()
    return {"saved": True}


async def setup_guide(db, batches):
    from app.services.trade import accepted

    profile = await latest(db, "org-profile")
    policy = await latest(db, "policy")
    config = await rules(db)
    roles = set(await db.scalars(select(User.role).where(User.is_active.is_(True))))
    units = accepted(await register(db))
    kinds = {u["kind"] for u in units}
    bank = await db.scalar(select(BankAccount.id).where(BankAccount.is_active.is_(True)).limit(1))
    calendar = await db.scalar(select(ContributionSchedule.id).where(
        ContributionSchedule.is_active.is_(True), ContributionSchedule.period_start_date <= today(),
        ContributionSchedule.period_end_date >= today()).limit(1))
    checks = [
        ("Organization details", bool(profile), "Enter registration details and the fiscal year start below."),
        ("Approved policy", bool(policy) and config.name != "Cooperative",
         "Review the name, contribution amounts, deadlines and governance rules under Executive → Rules."),
        ("Staff coverage", {"ADMIN","OFFICER","TREASURER","AUDITOR"} <= roles,
         "Confirm separate active administrator, officer, treasurer and auditor accounts in Settings."),
        ("Independent access review", config.review_access, "Enable privileged access review in Rules."),
        ("Organization structure", {"Branch","Department"} <= kinds,
         "Submit a branch and department in Register and have treasury approve them."),
        ("Banking", bool(bank), "Set up an active bank account."),
        ("Contribution period", bool(calendar), "Check for an active contribution schedule covering today."),
        ("Budget", any(u["kind"] == "Budget" and u["effective"] <= str(today()) <= u["due"] for u in units),
         "Approve a budget covering the current date in Register."),
        ("Migration queue clear", not any(not b["decision"] for b in batches),
         "Resolve outstanding import batches and reconcile the source totals before cutover."),
    ]
    return {"profile": dict(**profile.payload, id=str(profile.id)) if profile else None,
            "checks": [dict(name=n, observed=ok, instruction=i) for n,ok,i in checks]}


appointment_user = Depends(require_role(UserRole.MEMBER, UserRole.OFFICER, UserRole.ADMIN))


class Slot(BaseModel):
    day: date
    time: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):(?:00|30)$")
    location: str = Field(min_length=3, max_length=90)


class Booking(BaseModel):
    action: Literal["Book", "Cancel", "Complete"]
    previous: UUID


def local_clock():
    from datetime import datetime, timezone, timedelta
    return datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%dT%H:%M")


async def appointment_rows(db):
    from datetime import timedelta

    events = await db.scalars(select(Control).where(
        Control.kind.in_(["office-slot","office-visit"]),
        Control.through >= today()-timedelta(days=30)
    ).order_by(Control.created_at.desc(), Control.id.desc()))
    slots = []
    latest_action = {}
    for event in events:
        if event.kind == "office-slot":
            slots.append(event)
        else:
            latest_action.setdefault(event.payload["slot"], event)
    now = local_clock()
    active = set(await db.scalars(select(User.id).where(
        User.is_active.is_(True), User.role.in_(["ADMIN","OFFICER"]))))
    result = []
    for slot in slots:
        key = str(slot.id)
        last = latest_action.get(key)
        start = str(slot.through)+"T"+slot.payload["time"]
        status = last.payload["status"] if last else "Open"
        result.append(dict(id=key, start=start, location=slot.payload["location"],
                           owner=str(slot.author), available=slot.author in active,
                           member=last.payload["member"] if last else None,
                           previous=str(last.id) if last else key, status=status, future=start>now))
    return sorted(result, key=lambda r:r["start"])


@router.get("/appointments")
async def appointments(db: AsyncSession = session, user: User = appointment_user):
    result = []
    personal = user.role == "MEMBER"
    if personal:
        ensure(user.member_id, "Link a member account first")
    for slot in await appointment_rows(db):
        if personal:
            if slot["member"] != str(user.member_id) and not (
                slot["available"] and slot["future"] and slot["status"] == "Open"
            ):
                continue
            slot.pop("owner")
            slot.pop("member")
        elif user.role != "ADMIN" and slot["owner"] != str(user.id):
            continue
        result.append(slot)
    return {"slots":result}


@router.post("/appointments")
async def offer(p: Slot, db: AsyncSession = session,
                user: User = Depends(require_role(UserRole.OFFICER, UserRole.ADMIN))):
    from datetime import timedelta

    await lock(db, exclusive=True)
    start = str(p.day)+"T"+p.time
    ensure(local_clock() < start and p.day <= today()+timedelta(days=90),
           "Offer a future time within 90 days")
    ensure(len(p.location.strip()) >= 3, "Enter a location")
    ensure(not any(x["owner"] == str(user.id) and x["start"] == start and x["status"] != "Cancelled"
                   for x in await appointment_rows(db)), "You already have an appointment at this time")
    await record(db, "office-slot", user.id, p.model_dump(mode="json"), through=p.day)
    await db.commit()
    return {"saved":True}


@router.post("/appointments/{slot}")
async def book_visit(slot: UUID, p: Booking, db: AsyncSession = session, user: User = appointment_user):
    await lock(db, exclusive=True)
    rows = await appointment_rows(db)
    x = next((s for s in rows if s["id"] == str(slot)), None)
    ensure(x and x["previous"] == str(p.previous), "Slot changed. Refresh appointments.")
    member_id = x["member"]
    if user.role == "MEMBER":
        ensure(user.member_id, "Link a member account first")
        member_id = str(user.member_id)
        if p.action == "Book":
            ensure(x["future"] and x["available"] and x["status"] == "Open", "Slot unavailable")
            ensure(not any(s["member"] == member_id and s["future"] and s["status"] == "Booked"
                           for s in rows), "Cancel your existing booking before booking again")
        else:
            ensure(p.action == "Cancel" and x["member"] == member_id and x["future"]
                   and x["status"] == "Booked", "Booking unavailable")
    else:
        ensure(user.role == "ADMIN" or x["owner"] == str(user.id), "Unavailable appointment")
        ensure((p.action == "Cancel" and x["status"] in ("Booked","Open"))
               or (p.action == "Complete" and x["status"] == "Booked" and not x["future"]),
               "Invalid appointment transition")
    status = {"Book":"Booked", "Cancel":"Cancelled", "Complete":"Completed"}[p.action]
    await record(db, "office-visit", user.id, dict(slot=str(slot),member=member_id,
                 previous=x["previous"], status=status), key="visit/"+x["previous"],
                 through=date.fromisoformat(x["start"][:10]))
    await db.commit()
    return {"status":status}
