"""Time-limited field requests and reviewed operational plans."""

import hashlib
import secrets
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.enterprise import checker, dispatch, ensure, inbox_reader, reader, session
from app.models import (
    ContractorContract,
    Control,
    Lease,
    MaintenanceWorkOrder,
    Project,
    ProjectMilestone,
    RentalUnit,
    RentInvoice,
    User,
)
from app.services.controls import lock, record, today
from app.services.planning import liquidity

router = APIRouter()


class Plan(BaseModel):
    delay: int = Field(ge=0, le=90, default=0)
    collection: int = Field(ge=0, le=100, default=95)
    vacancy: int = Field(ge=0, le=100, default=0)
    extra: Decimal = Field(ge=0, decimal_places=2, max_digits=15, default=Decimal(0))
    buffer: Decimal = Field(ge=0, decimal_places=2, max_digits=15, default=Decimal(0))


@router.post("/liquidity")
async def forecast(p: Plan, db: AsyncSession = session, user: User = reader):
    return await liquidity(db, **p.model_dump())


class Request(BaseModel):
    detailed: bool = False
    kind: Literal["Tenant", "Contractor", "Technician"]
    target: UUID
    subject: str = Field(min_length=4, max_length=150)


def active(x):
    if isinstance(x, MaintenanceWorkOrder):
        return x.status in ("REPORTED", "APPROVED", "IN_PROGRESS")
    if isinstance(x, Lease):
        return (
            x.status == "ACTIVE"
            and x.lease_start <= today()
            and (not x.lease_end or x.lease_end >= today())
        )
    return x and x.status == "ACTIVE"


def reference(x):
    if isinstance(x, Lease):
        return x.lease_number
    if isinstance(x, MaintenanceWorkOrder):
        return x.work_order_number
    return x.contract_number


models = {"Tenant": Lease, "Contractor": ContractorContract, "Technician": MaintenanceWorkOrder}


async def source(db, p):
    x = await db.get(models[p.kind], p.target)
    ensure(x and active(x), "This item is no longer active")
    return x


async def event(db, i, code):
    return await db.scalar(select(Control).where(Control.key == f"field-{code}-{i}"))


@router.get("/requests")
async def queue(db: AsyncSession = session, user: User = reader):
    options = []
    for kind, model in models.items():
        for x in await db.scalars(select(model)):
            if active(x):
                options.append({"kind": kind, "target": str(x.id), "label": reference(x)})
    items = []
    events = {
        x.key: x
        for x in await db.scalars(
            select(Control).where(
                Control.kind.in_(["field-issue", "field-revoke", "field-answer", "field-close"])
            )
        )
    }
    for x in await db.scalars(
        select(Control).where(Control.kind == "field").order_by(Control.created_at.desc())
    ):
        issue, revoked, answer, close = [
            events.get(f"field-{code}-{x.id}") for code in ("issue", "revoke", "answer", "close")
        ]
        expires = issue.payload["expires"] if issue else None
        state = (
            "Closed"
            if close
            else "Replied"
            if answer
            else "Revoked"
            if revoked
            else "Pending"
            if not issue
            else "Expired"
            if datetime.fromisoformat(expires) <= datetime.now(UTC)
            else "Issued"
        )
        items.append(
            dict(
                id=x.id,
                **x.payload,
                own=x.author == user.id,
                status=state,
                expires=expires,
                reply=answer.payload["text"] if answer else None,
                inspection=answer.payload.get("inspection") if answer else None,
                outcome=close.payload["text"] if close else None,
            )
        )
    return {"options": options, "items": items}


@router.post("/requests")
async def request(p: Request, db: AsyncSession = session, user: User = dispatch):
    x = await source(db, p)
    item = await record(
        db, "field", user.id, dict(**p.model_dump(mode="json"), reference=reference(x))
    )
    key = str(item.id)
    await db.commit()
    return {"id": key}


@router.post("/issue/{i}")
async def issue(i: UUID, response: Response, db: AsyncSession = session, user: User = checker):
    await lock(db, exclusive=True)
    item = await db.get(Control, i)
    ensure(
        item
        and item.kind == "field"
        and item.author != user.id
        and not await event(db, i, "issue")
        and not await event(db, i, "revoke"),
        "Request unavailable",
    )
    await source(db, Request.model_validate(item.payload))
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(UTC) + timedelta(hours=48)).isoformat()
    await record(
        db,
        "field-issue",
        user.id,
        {"digest": hashlib.sha256(token.encode()).hexdigest(), "expires": expires},
        f"field-issue-{i}",
    )
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"token": token}


class Text(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=3, max_length=500)


@router.post("/resolve/{i}")
async def resolve(i: UUID, p: Text, db: AsyncSession = session, user: User = reader):
    ensure(user.role != "AUDITOR", "Read-only role")
    await lock(db, exclusive=True)
    item = await db.get(Control, i)
    ensure(
        item
        and item.kind == "field"
        and not await event(db, i, "revoke")
        and not await event(db, i, "close"),
        "Request unavailable",
    )
    code = "close" if await event(db, i, "answer") else "revoke"
    await record(db, "field-" + code, user.id, p.model_dump(), f"field-{code}-{i}")
    await db.commit()
    return {"ok": True}


class FieldReply(Text):
    inspection: Literal["Completed", "Parts needed", "Unsafe", "Further visit"] | None = None


class Access(BaseModel):
    id: UUID
    token: str = Field(min_length=43, max_length=43)
    reply: FieldReply | None = None


@router.post("/access")
async def access(p: Access, response: Response, db: AsyncSession = session):
    response.headers["Cache-Control"] = "no-store"
    if p.reply:
        await lock(db, exclusive=True)
    issued = await event(db, p.id, "issue")
    if (
        not issued
        or not secrets.compare_digest(
            issued.payload["digest"], hashlib.sha256(p.token.encode()).hexdigest()
        )
        or datetime.fromisoformat(issued.payload["expires"]) <= datetime.now(UTC)
        or await event(db, p.id, "revoke")
        or await event(db, p.id, "answer")
    ):
        raise HTTPException(404, "Request unavailable")
    item = await db.get(Control, p.id)
    issuer = await db.get(User, issued.author)
    author = await db.get(User, item.author)
    ensure(
        issuer.is_active
        and issuer.role == "TREASURER"
        and author.is_active
        and author.role in ("ADMIN", "OFFICER"),
        "Request unavailable",
    )
    req = Request.model_validate(item.payload)
    x = await source(db, req)
    if p.reply:
        if p.reply.inspection:
            ensure(req.kind == "Technician", "Only work orders support inspection results")
        await record(db, "field-answer", None, p.reply.model_dump(), f"field-answer-{p.id}")
        await db.commit()
        return {"ok": True}
    columns = []
    if req.detailed and req.kind == "Tenant":
        columns = ["Invoice", "Due", "Status", "Rent", "Paid", "Balance"]
        lines = [[r.invoice_number, str(r.due_date), r.status, str(r.rent_amount),
                  str(r.paid_amount), str(r.rent_amount-r.paid_amount)]
                 for r in await db.scalars(select(RentInvoice).where(
                     RentInvoice.lease_id == x.id, RentInvoice.status != "CANCELLED"
                 ).order_by(RentInvoice.due_date, RentInvoice.invoice_number))]
    elif req.detailed and req.kind == "Contractor":
        from app.models import ContractorRetention, Expense

        columns = ["Milestone", "Certificate", "Status", "Gross", "Net", "Payment", "Retention", "Release due", "Release"]
        rows = await db.execute(select(ProjectMilestone, Expense.status, ContractorRetention)
            .outerjoin(Expense, ProjectMilestone.expense_id == Expense.id)
            .outerjoin(ContractorRetention, (ContractorRetention.milestone_id == ProjectMilestone.id)
                       & (ContractorRetention.contract_id == x.id))
            .where(ProjectMilestone.contract_id == x.id).order_by(ProjectMilestone.milestone_number))
        lines = [[m.title, m.engineer_certificate_ref or "-", m.status, str(m.gross_amount),
                  str(m.net_payable_amount), payment or "-", str(m.retention_amount),
                  str(held.release_due_date) if held else "-", held.status if held else "-"]
                 for m, payment, held in rows]
    elif req.kind == "Tenant":
        lines = [
            [r.invoice_number, str(r.due_date), str(r.rent_amount - r.paid_amount)]
            for r in await db.scalars(
                select(RentInvoice)
                .where(
                    RentInvoice.lease_id == x.id,
                    RentInvoice.status.in_(["OVERDUE", "ISSUED", "PARTIALLY_PAID"]),
                )
                .order_by(RentInvoice.due_date)
            )
        ]
    elif req.kind == "Contractor":
        lines = [
            [r.title, r.status, str(r.net_payable_amount)]
            for r in await db.scalars(
                select(ProjectMilestone)
                .where(ProjectMilestone.contract_id == x.id)
                .order_by(ProjectMilestone.milestone_number)
            )
        ]
    else:
        unit = await db.get(RentalUnit, x.rental_unit_id) if x.rental_unit_id else None
        lines = [[unit.unit_number if unit else "Common area", x.category, x.priority, x.status]]
    return {"columns": columns, "kind": req.kind, "reference": reference(x), "subject": req.subject, "lines": lines}


class Placement(BaseModel):
    floor: str = Field(min_length=1, max_length=24)
    column: int = Field(ge=1, le=12)
    row: int = Field(ge=1, le=20)
    width: int = Field(ge=1, le=12)
    height: int = Field(ge=1, le=20)
    version: UUID | None = None


async def layout(db):
    latest = {}
    for x in await db.scalars(
        select(Control).where(Control.kind == "unit-plan").order_by(Control.created_at.desc())
    ):
        latest.setdefault(x.payload["unit"], dict(**x.payload, version=str(x.id)))
    return latest


@router.post("/units/{i}")
async def place(i: UUID, p: Placement, db: AsyncSession = session, user: User = dispatch):
    await lock(db, exclusive=True)
    u = await db.get(RentalUnit, i)
    ensure(
        u and p.column + p.width <= 13 and p.row + p.height <= 21 and p.floor.strip(),
        "Outside the floor grid",
    )
    plans = await layout(db)
    ensure(
        plans.get(str(i), {}).get("version") == (str(p.version) if p.version else None),
        "Plan changed. Refresh before saving.",
    )
    for k, v in plans.items():
        if k == str(i) or v["site"] != str(u.property_id) or v["floor"] != p.floor.strip():
            continue
        ensure(
            p.column + p.width <= v["column"]
            or v["column"] + v["width"] <= p.column
            or p.row + p.height <= v["row"]
            or v["row"] + v["height"] <= p.row,
            "Another unit occupies this space",
        )
    await record(
        db,
        "unit-plan",
        user.id,
        dict(
            **p.model_dump(exclude={"version", "floor"}),
            floor=p.floor.strip(),
            unit=str(i),
            site=str(u.property_id),
        ),
    )
    await db.commit()
    return {"ok": True}


class Survey(BaseModel):
    percent: Decimal = Field(ge=0, le=100, decimal_places=2)
    remaining: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    certificate: str = Field(min_length=3, max_length=100)


@router.post("/survey/{i}")
async def survey(i: UUID, p: Survey, db: AsyncSession = session, user: User = dispatch):
    await lock(db, exclusive=True)
    project = await db.get(Project, i)
    ensure(project, "Missing project")
    await record(
        db,
        "survey",
        user.id,
        dict(
            **p.model_dump(mode="json"),
            project=str(i),
            start=str(project.start_date),
            target=str(project.target_completion_date) if project.target_completion_date else None,
            budget=str(project.budget),
            spent=str(project.spent),
        ),
    )
    await db.commit()
    return {"ok": True}


def earned_value(x, day):
    budget = Decimal(x["budget"])
    spent = Decimal(x["spent"])
    earned = budget * Decimal(x["percent"]) / 100
    metrics = dict(earned=f"{earned:.2f}", cpi=f"{earned/spent:.2f}" if spent else None,
                   headroom=f"{budget-spent-Decimal(x['remaining']):.2f}")
    if x.get("start") and x.get("target"):
        start, target = date.fromisoformat(x["start"]), date.fromisoformat(x["target"])
        if target > start:
            elapsed = min(max((day-start).days, 0), (target-start).days)
            planned = budget * elapsed / (target-start).days
            metrics.update(planned=f"{planned:.2f}", schedule=f"{earned-planned:.2f}",
                           spi=f"{earned/planned:.2f}" if planned else None)
    return metrics


@router.get("/plans")
async def plans(db: AsyncSession = session, user: User = reader):
    rows = []
    for s in await db.scalars(
        select(Control).where(Control.kind == "survey").order_by(Control.created_at.desc())
    ):
        x = s.payload
        earned = Decimal(x["budget"]) * Decimal(x["percent"]) / 100
        rows.append(
            dict(
                **x,
                date=str(s.through),
                **earned_value(x, s.through),
                variance=f"{earned - Decimal(x['spent']):.2f}",
                forecast=str(Decimal(x["spent"]) + Decimal(x["remaining"])),
            )
        )
    return {"layout": await layout(db), "surveys": rows}


class Question(BaseModel):
    text: str = Field(min_length=3, max_length=160)


@router.post("/report")
async def ask(q: Question, db: AsyncSession = session, user: User = reader):
    import re
    from calendar import monthrange
    from datetime import date

    from app.services.board import report
    from app.services.trade import month

    text = q.text.lower().strip().rstrip("?")
    day = today()
    comparison = re.fullmatch(
        r"(?:compare|explain|why did) (revenue|expenses|surplus|net result)(?: change| increase| decrease)?"
        r"(?: in| for)? (last month|[12]\d{3}-(?:0[1-9]|1[0-2]))"
        r"(?: (?:vs\.?|with|against|and) ([12]\d{3}-(?:0[1-9]|1[0-2])))?", text)
    if comparison:
        metric, period, earlier = comparison.groups()
        index = month(day) - 1 if period == "last month" else month(date.fromisoformat(period+"-01"))
        prior = month(date.fromisoformat(earlier+"-01")) if earlier else index-1
        ensure(1900*12 <= prior < index < month(day), "Choose a completed month followed by an earlier comparison month")

        async def period_book(i):
            y, k = divmod(i,12)
            return await report(db, date(y,k+1,1), date(y,k+1,monthrange(y,k+1)[1]))

        current_book = await period_book(index)
        earlier_book = await period_book(prior)
        return explain_variance(metric, earlier_book, current_book, prior, index)
    m = re.fullmatch(
        r"(?:show |what was |what is |give me |how much was )?(?:the )?(revenue|expenses|cash flow|balance sheet|income statement|closing cash|net result|surplus|assets|liabilities)(?: in| for| at)? (this month|last month|this year|last year|last quarter|[12][0-9]{3}-(?:0[1-9]|1[0-2]))",
        text,
    )
    ensure(m, "Choose a supported metric and period from the examples.")
    metric, period = m.groups()
    end = day
    if period.endswith("year"):
        start = date(day.year - int(period == "last year"), 1, 1)
        if period == "last year":
            end = start.replace(month=12, day=31)
    else:
        if period == "last quarter":
            y, k = divmod(month(day) // 3 * 3 - 3, 12)
            start = date(y, k + 1, 1)
            end = date(y, k + 3, monthrange(y, k + 3)[1])
        else:
            start = day.replace(day=1)
            if period == "last month":
                start = (start - timedelta(days=1)).replace(day=1)
            if "-" in period:
                start = date.fromisoformat(period + "-01")
            ensure(start <= day, "Choose a past or current period")
            end = min(day, start.replace(day=monthrange(start.year, start.month)[1]))
    book = await report(db, start, end)
    statements = book["statements"]
    name = {
        "cash flow": "Cash flow · 1010",
        "income statement": "Income statement",
        "balance sheet": "Balance sheet",
    }.get(metric)
    if name:
        lines = statements[name]
    elif metric in ("revenue", "expenses", "liabilities"):
        lines = [
            row
            for group in statements.values()
            for row in group
            if not row[0] and row[1].lower() == metric
        ]
    else:
        lines = [
            [
                "",
                metric.title(),
                "",
                book["summary"]["Net result" if metric == "surplus" else metric.capitalize()],
            ]
        ]
    return {
        "from": str(start),
        "to": str(end),
        "lines": lines,
        "summary": book["narrative"],
        "balanced": book["balanced"],
    }


@router.get("/timeline")
async def timeline(db: AsyncSession = session, user: User = reader):
    return [
        dict(
            period=str(x.through)[:7],
            **x.payload["summary"],
            balanced=x.payload["balanced"],
            narrative=x.payload["narrative"],
            operations=x.payload["operations"],
            movements=x.payload["movements"],
            decisions=x.payload["decisions"],
        )
        for x in await db.scalars(
            select(Control)
            .where(Control.kind == "board", Control.key.like("Month/%"))
            .order_by(Control.through.desc())
            .limit(60)
        )
    ]


@router.get("/company")
async def company(db: AsyncSession = session, user: User = inbox_reader):
    from app.services.controls import latest

    row = await latest(db, "simulation")
    return {"simulation": bool(row)}


class Finding(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    owner: UUID
    severity: Literal["Medium","High","Critical"]
    subject: str = Field(min_length=5,max_length=160)
    evidence: str = Field(min_length=5,max_length=500)
    due: date


class FollowUp(Text):
    previous: UUID
    action: Literal["Respond","Return","Verify"]


async def finding_history(db):
    trails = {}
    for step in await db.scalars(select(Control).where(Control.kind=="finding_step").order_by(Control.created_at,Control.id)):
        trails.setdefault(step.payload["finding"],[]).append(step)
    return trails


@router.get("/findings")
async def findings(db: AsyncSession = session, user: User = reader):
    people = {str(p.id):p.username for p in await db.scalars(select(User).where(
        User.role.in_(["TREASURER","OFFICER","ADMIN"]),User.is_active.is_(True)))}
    trails = await finding_history(db)
    items = []
    auditor = user.role == "AUDITOR"
    for case in await db.scalars(select(Control).where(Control.kind=="finding").order_by(Control.through)):
        own = case.payload["owner"] == str(user.id)
        if not auditor and not own:
            continue
        steps = trails.get(str(case.id),[])
        last = steps[-1] if steps else case
        action = last.payload.get("action","Open")
        status = {"Respond":"Awaiting verification","Verify":"Verified","Return":"Returned","Open":"Open"}[action]
        actions = []
        if action == "Respond" and auditor and last.author != user.id and not own:
            actions = ["Verify","Return"]
        elif action in ("Open","Return") and own and not auditor:
            actions = ["Respond"]
        items.append({**case.payload, "id":str(case.id),"previous":str(last.id),
            "assignee":people.get(case.payload["owner"],"Inactive assignee"),
            "status":status,"overdue":action!="Verify" and case.through < today(),
            "actions":actions,"steps":[{"day":str(x.through),"actor":str(x.author),
                                       **x.payload} for x in steps]})
    return {"items":items,"owners":people if auditor else {}}


@router.post("/findings")
async def raise_finding(p: Finding,db: AsyncSession = session,user: User = reader):
    if user.role != "AUDITOR":
        raise HTTPException(403,"Auditor required")
    await lock(db,exclusive=True)
    person = await db.get(User,p.owner)
    ensure(person and person.is_active and person.role in ("OFFICER","TREASURER","ADMIN")
           and person.id != user.id and p.due >= today(),"Choose an active owner and valid deadline")
    case = await record(db,"finding",user.id,p.model_dump(mode="json"),through=p.due)
    key = str(case.id)
    await db.commit()
    return {"id":key}


@router.post("/findings/{item}")
async def follow_up(item: UUID,p: FollowUp,db: AsyncSession = session,user: User = reader):
    await lock(db,exclusive=True)
    state = await findings(db,user)
    case = next((x for x in state["items"] if x["id"] == str(item)),None)
    if not case or p.action not in case["actions"]:
        raise HTTPException(403,"This action is unavailable")
    ensure(str(p.previous)==case["previous"],"Finding changed. Refresh first.")
    await record(db,"finding_step",user.id,{"finding":str(item),**p.model_dump(mode="json")},
                 key=f"finding-step/{p.previous}")
    await db.commit()
    return {"saved":True}


class ConstructionPlan(BaseModel):
    spend: Decimal = Field(gt=0, decimal_places=2, max_digits=15)
    week: int = Field(ge=1, le=13)
    overrun: int = Field(ge=0, le=200)
    delay: int = Field(ge=0, le=13)
    buffer: Decimal = Field(ge=0, decimal_places=2, max_digits=15)


@router.post("/compare")
async def construction_plan(p: ConstructionPlan, db: AsyncSession = session, user: User = reader):
    from app.services.scenarios import compare

    plan = await liquidity(db, **Plan(buffer=p.buffer).model_dump())
    return compare(plan, **p.model_dump())


class ReplayRange(BaseModel):
    start: date
    end: date
    basis: Literal["recorded", "restated"]


@router.post("/replay")
async def replay(p: ReplayRange, db: AsyncSession = session, user: User = reader):
    from sqlalchemy import case, func
    from app.models import Account, JournalEntry, JournalLine
    from app.services.outlook import money

    ensure(date(1900,1,1) <= p.start <= p.end <= today(), "Select two ordered dates through today")

    def cutoff(day):
        # End of local business day expressed in UTC, including for naive SQLite storage.
        return datetime.combine(day, datetime.min.time(), tzinfo=UTC) + timedelta(hours=21)

    first = JournalEntry.entry_date <= p.start
    last = JournalEntry.entry_date <= p.end
    if p.basis == "recorded":
        first = first & (JournalEntry.posted_at < cutoff(p.start))
        last = last & (JournalEntry.posted_at < cutoff(p.end))
    keys = Account.code, Account.name, Account.account_type
    net = JournalLine.debit_amount - JournalLine.credit_amount
    query = (select(*keys, func.sum(case((first, net), else_=0)), func.sum(net))
             .select_from(JournalLine)
             .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
             .join(Account, Account.id == JournalLine.account_id)
             .where(last).group_by(*keys).order_by(Account.code))
    rows = []
    before = after = Decimal(0)
    for code, name, kind, opening, closing in await db.execute(query):
        rows.append([code, name, kind, money(opening), money(closing), money(closing-opening)])
        before += opening
        after += closing
    return dict(rows=rows, basis=p.basis, start=p.start, end=p.end,
                differences=[money(before), money(after)])


def explain_variance(metric, earlier, current, prior, index):
    from app.services.board import money

    def collect(book):
        values = {}
        for code, name, kind, value in book["statements"]["Income statement"]:
            if not code or (metric == "expenses" and kind != "EXPENSE") or (
                metric == "revenue" and kind != "REVENUE"
            ):
                continue
            amount = Decimal(value.replace(",", ""))
            if kind == "EXPENSE" and metric != "expenses":
                amount = -amount
            values[code] = (name, amount)
        return values

    left, right = collect(earlier), collect(current)
    accounts = []
    start = f"{prior//12}-{prior%12+1:02}"
    end = f"{index//12}-{index%12+1:02}"
    for code in sorted(left.keys() | right.keys()):
        name = (right.get(code) or left[code])[0]
        a = left.get(code, ("",Decimal(0)))[1]
        b = right.get(code, ("",Decimal(0)))[1]
        accounts.append((code, name, a, b, b-a))
    accounts.sort(key=lambda row: abs(row[4]), reverse=True)
    lines = [["Code","Account",start,end,"Change"]]
    lines.extend([[code, name, money(a), money(b), money(diff)] for code,name,a,b,diff in accounts])
    totals = [sum((row[i] for row in accounts),Decimal(0)) for i in (2,3,4)]
    lines.append(["",metric.title(), *[money(x) for x in totals]])
    summary = f"{metric.title()} changed by ETB {money(totals[2])}."
    if accounts and accounts[0][4]:
        summary += f" Largest account movement was {accounts[0][1]} at ETB {money(accounts[0][4])}."
    if not left or not right:
        summary += " At least one month has no matching postings. Check coverage before interpreting the change."
    if metric in ("surplus", "net result"):
        summary += " Expenses reduce the reported result."
    return {"from":start, "to":end, "summary":summary, "lines":lines,
            "balanced":earlier["balanced"] and current["balanced"]}


@router.get("/statements")
async def party_statements(db: AsyncSession = session, user: User = reader):
    from app.services.outlook import money
    from app.services.trade import accepted, approved_children, register

    groups = {}
    rows = await register(db)
    day = today()
    for item in sorted(accepted(rows), key=lambda r: (r["effective"], r["reference"])):
        if item["kind"] not in ("Invoice", "Bill", "Asset"):
            continue
        side = "Customer" if item["kind"] == "Invoice" else "Supplier"
        party = item.get("party")
        # Never combine unidentified counterparties, even if descriptions match.
        key = (side, party, None if party else item["id"])
        group = groups.setdefault(key, dict(side=side, party=party, reference=item["reference"],
                                            charged=Decimal(0), paid=Decimal(0), balance=Decimal(0),
                                            aging=[Decimal(0)]*5, items=[]))
        amount = Decimal(item["amount"])
        applications = sorted((r for r in approved_children(rows,item) if r["kind"] == "Settlement"),
                              key=lambda r: r["effective"])
        paid = sum((Decimal(r["amount"]) for r in applications), Decimal(0))
        due = date.fromisoformat(item["due"])
        days = (day - due).days
        group["aging"][sum(days > n for n in (0,30,60,90))] += amount-paid
        group["charged"] += amount
        group["paid"] += paid
        group["balance"] += amount-paid
        group["items"].append(dict(reference=item["reference"], date=item["effective"], due=item["due"],
                                   amount=money(amount), paid=money(paid), balance=money(amount-paid),
                                   settlements=[[r["reference"],r["effective"],money(Decimal(r["amount"]))]
                                                for r in applications]))
    for group in groups.values():
        for field in ("charged","paid","balance"):
            group[field] = money(group[field])
        group["aging"] = [money(x) for x in group["aging"]]
    return {"day":day,"groups":list(groups.values())}
