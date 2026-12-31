"""Point-in-time management reporting. Money crosses JSON boundaries as strings."""

import asyncio
import logging
from datetime import date, datetime, timedelta, UTC

from sqlalchemy import case, func, select

from app.models import (
    Fund,
    FundTransfer,
    Account,
    ApprovalRequest,
    BankStatementLine,
    Control,
    Expense,
    JournalEntry,
    JournalLine,
    Member,
    MemberSettlement,
    Project,
    RentalUnit,
    RentInvoice,
    ContractorRetention,
    BoardResolution,
    Contribution,
)
from app.services.controls import rules, reconciliation, record, today, lock, ZERO

DAY = timedelta(days=1)


def money(n):
    return f"{n:,.2f}"


async def movements(db, start, end):
    from collections import defaultdict

    sums = defaultdict(lambda: [ZERO, ZERO, ZERO])
    funds = list(await db.scalars(select(Fund).order_by(Fund.name)))
    labels = {r.id: r.name for r in funds}
    lookup = {
        r.fund_type: r.id for r in funds if sum(f.fund_type == r.fund_type for f in funds) == 1
    }
    codes = {
        "2010": "MEMBER_EQUITY",
        "4010": "OPERATING",
        "4020": "RENTAL_INCOME",
        "5010": "OPERATING",
        "1050": "PROJECT",
        "2040": "PROJECT",
    }
    query = (
        select(
            Account.code,
            JournalLine.fund_id,
            func.sum(JournalLine.credit_amount),
            func.sum(JournalLine.debit_amount),
        )
        .select_from(JournalLine)
        .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(JournalEntry.entry_date.between(start, end), Account.code.in_(codes))
        .group_by(Account.code, JournalLine.fund_id)
    )
    for code, fund, credit, debit in await db.execute(query):
        values = sums[fund or lookup.get(codes[code])]
        values[0] += credit
        values[1] += debit
    for x in await db.scalars(
        select(FundTransfer).where(FundTransfer.transfer_date.between(start, end))
    ):
        sums[x.source_fund_id][2] -= x.amount
        sums[x.destination_fund_id][2] += x.amount
    return [
        [
            labels.get(key, "Unassigned"),
            money(cr),
            money(dr),
            money(transfers),
            money(cr - dr + transfers),
        ]
        for key, (cr, dr, transfers) in sums.items()
    ]


async def report(db, start, end):
    policy = await rules(db)
    net = JournalLine.debit_amount - JournalLine.credit_amount
    prior = JournalEntry.entry_date < start
    cols = Account.code, Account.name, Account.account_type
    query = (
        select(
            *cols,
            func.sum(case((prior, net), else_=ZERO)),
            func.sum(case((prior, ZERO), else_=JournalLine.debit_amount)),
            func.sum(case((prior, ZERO), else_=JournalLine.credit_amount)),
        )
        .select_from(JournalLine)
        .join(Account, Account.id == JournalLine.account_id)
        .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
        .where(JournalEntry.entry_date <= end)
        .group_by(*cols)
        .order_by(Account.code)
    )
    statements = {"Income statement": [], "Balance sheet": [], "Cash flow · 1010": []}
    proceeds = costs = assets = liabilities = capital = accumulated = ZERO
    opening = inflow = outflow = ZERO
    for code, name, kind, before, dr, cr in await db.execute(query):
        movement = dr - cr
        balance = before + movement
        if code == "1010":
            opening, inflow, outflow = before, dr, cr
        if kind in ("REVENUE", "EXPENSE"):
            accumulated -= balance
            if kind == "REVENUE":
                proceeds -= movement
            else:
                costs += movement
            statements["Income statement"].append(
                [code, name, kind, money(-movement if kind == "REVENUE" else movement)]
            )
        else:
            if kind == "ASSET":
                assets += balance
            elif kind == "LIABILITY":
                liabilities -= balance
            elif kind == "EQUITY":
                capital -= balance
            statements["Balance sheet"].append(
                [code, name, kind, money(balance if kind == "ASSET" else -balance)]
            )
    earnings = proceeds - costs
    gap = assets - liabilities - capital - accumulated
    statements["Income statement"] += [
        ["", "Revenue", "", money(proceeds)],
        ["", "Expenses", "", money(costs)],
        ["", "Net result", "", money(earnings)],
    ]
    statements["Balance sheet"] += [
        ["", "Assets", "", money(assets)],
        ["", "Liabilities", "", money(liabilities)],
        ["", "Recorded equity", "", money(capital)],
        ["", "Cumulative unclosed earnings", "", money(accumulated)],
        ["", "Liabilities and equity", "", money(liabilities + capital + accumulated)],
        ["", "Difference", "", money(gap)],
    ]
    cash = opening + inflow - outflow
    statements["Cash flow · 1010"] = [
        ["1010", "Opening", "", money(opening)],
        ["1010", "Inflows", "", money(inflow)],
        ["1010", "Outflows", "", money(outflow)],
        ["1010", "Closing", "", money(cash)],
    ]
    cash_sources = [
        [kind, money(received), money(paid), money(received - paid)]
        for kind, received, paid in await db.execute(
            select(
                JournalEntry.source_type,
                func.sum(JournalLine.debit_amount),
                func.sum(JournalLine.credit_amount),
            )
            .select_from(JournalLine)
            .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
            .join(Account, Account.id == JournalLine.account_id)
            .where(Account.code == "1010", JournalEntry.entry_date.between(start, end))
            .group_by(JournalEntry.source_type)
            .order_by(JournalEntry.source_type)
        )
    ]
    funds, projects = await reconciliation(db)
    exceptions = sum(not x.is_reconciled for x in funds + projects)
    checks = [
        [
            x.fund_name,
            money(x.ledger_balance),
            money(x.cached_balance),
            money(x.variance),
            "Matched" if x.is_reconciled else "Review",
        ]
        for x in funds
    ]
    if await db.scalar(
        select(Account.id).where(Account.code == "3010", Account.is_active.is_(True))
    ):
        from app.services.ledger_service import ledger_service

        share = await ledger_service.reconcile_share_capital(db)
        matched = share.is_reconciled and not share.discrepancies
        exceptions += int(not matched)
        checks.append(
            [
                "Share register · 3010",
                money(share.ledger_balance),
                money(share.registry_total),
                money(share.variance),
                "Matched" if matched else "Review",
            ]
        )
    else:
        exceptions += 1
        checks.append(["Share register · 3010", "—", "—", "—", "Unavailable"])
    budgets = {p.id: p.budget for p in await db.scalars(select(Project))}
    construction = [
        [
            p.project_name,
            money(budgets[p.project_id]),
            money(p.ledger_spent),
            money(p.cached_spent),
            money(budgets[p.project_id] - p.cached_spent),
            "Matched" if p.is_reconciled else "Review",
        ]
        for p in projects
    ]
    operations = []

    async def metric(label, table, condition, amount=None):
        n, value = (
            await db.execute(
                select(func.count(), func.sum(amount if amount is not None else 0))
                .select_from(table)
                .where(condition)
            )
        ).one()
        operations.append([label, n, money(value or ZERO) if amount is not None else "—"])
        return n

    await metric("Active members", Member, Member.status == "ACTIVE")
    await metric(
        "Pending contributions",
        Contribution,
        Contribution.status == "RECORDED",
        Contribution.total_amount,
    )
    await metric("Units occupied", RentalUnit, RentalUnit.is_occupied.is_(True))
    await metric(
        "Vacant units", RentalUnit, RentalUnit.is_occupied.is_(False), RentalUnit.monthly_rent
    )
    await metric(
        "Overdue rent",
        RentInvoice,
        (RentInvoice.due_date < today())
        & RentInvoice.status.in_(["ISSUED", "PARTIALLY_PAID", "OVERDUE"]),
        RentInvoice.rent_amount - RentInvoice.paid_amount,
    )
    await metric(
        "Outstanding exits and withdrawals",
        MemberSettlement,
        MemberSettlement.status.in_(["PENDING_APPROVAL", "PARTIALLY_PAID", "APPROVED"]),
        MemberSettlement.total_approved_amount - MemberSettlement.paid_amount,
    )
    await metric(
        "Vouchers awaiting payment or review",
        Expense,
        Expense.status.in_(["APPROVED", "SUBMITTED"]),
        Expense.amount,
    )
    await metric(
        "Contractor retention held",
        ContractorRetention,
        ContractorRetention.status == "HELD",
        ContractorRetention.retention_amount,
    )
    await metric(
        "Approvals pending",
        ApprovalRequest,
        ApprovalRequest.current_status.in_(["PENDING_L1", "PENDING_L2"]),
        ApprovalRequest.amount,
    )
    unmatched = await metric(
        "Unresolved bank lines",
        BankStatementLine,
        BankStatementLine.status.in_(["UNRECONCILED", "MATCHED", "SUSPENSE"]),
        BankStatementLine.amount,
    )
    decisions = [
        [title, status]
        for title, status in await db.execute(
            select(BoardResolution.title, BoardResolution.status)
            .order_by(BoardResolution.created_at.desc())
            .limit(10)
        )
    ]
    result_word = "surplus" if earnings >= ZERO else "deficit"
    change_word = "rose" if inflow >= outflow else "fell"
    narrative = (
        f"Revenue of ETB {money(proceeds)} and expenses of ETB {money(costs)} produced a {result_word} of ETB {money(abs(earnings))}. "
        + (
            f"Cash {change_word} by ETB {money(abs(inflow - outflow))}."
            if inflow != outflow
            else "Closing cash was unchanged."
        )
        + f" Liabilities at period end were ETB {money(liabilities)}."
    )
    return dict(
        narrative=narrative,
        name=policy.name,
        start=str(start),
        end=str(end),
        collected=datetime.now(UTC).isoformat(),
        summary={
            "Closing cash": money(cash),
            "Cash movement": money(inflow - outflow),
            "Net result": money(earnings),
            "Assets": money(assets),
        },
        balanced=gap == 0,
        exceptions=exceptions,
        unmatched=unmatched,
        cash_sources=cash_sources,
        movements=await movements(db, start, end),
        statements=statements,
        funds=checks,
        projects=construction,
        operations=operations,
        decisions=decisions,
    )


def periods(day: date):
    sunday = day - timedelta(days=day.weekday() + 1)
    last = day.replace(day=1) - DAY
    return [("Week", sunday - timedelta(days=6), sunday), ("Month", last.replace(day=1), last)]


async def archive_due(db):
    todo = []
    for label, start, end in periods(today()):
        previous = await db.scalar(
            select(func.max(Control.through)).where(
                Control.kind == "board", Control.key.like(label + "/%")
            )
        )
        todo.append((label, start, end))
        while previous and previous + DAY < start:
            end = start - DAY
            start = end - timedelta(days=6) if label == "Week" else end.replace(day=1)
            todo.append((label, start, end))
    for label, start, end in sorted(todo, key=lambda row: row[2]):
        key = f"{label}/{end}"
        # Recheck inside the transaction lock so multiple API workers produce a single snapshot.
        exists = select(Control.id).where(Control.key == key)
        if not await db.scalar(exists):
            await lock(db, exclusive=True)
            if not await db.scalar(exists):
                await record(db, "board", None, await report(db, start, end), key, end)
        await db.commit()


async def run_jobs(factory, jobs):
    from time import monotonic

    results = []
    for name, task in jobs:
        start = monotonic()
        try:
            async with factory() as db:
                outcome = await task(db)
                await db.commit()
            state = outcome if isinstance(outcome, str) else "Completed"
        except Exception:
            logging.getLogger(__name__).exception("Scheduled job failed: %s", name)
            state = "Failed"
        results.append(dict(name=name, state=state, milliseconds=round((monotonic()-start)*1000)))
    return results


async def worker():
    from app.database import async_session_factory
    from app.services.alerts import deliver
    from app.services.outlook import snapshot
    from app.services.workflows import assurance, route_open

    jobs = [("Board archive", archive_due), ("Financial snapshot", snapshot),
            ("Exception routing", route_open), ("Daily controls", assurance),
            ("Alert delivery", deliver)]
    while True:
        try:
            started = datetime.now(UTC)
            results = await run_jobs(async_session_factory, jobs)
            async with async_session_factory() as db:
                await record(db, "worker-cycle", None,
                             dict(started=started.isoformat(), jobs=results))
                await db.commit()
        except Exception:
            logging.getLogger(__name__).exception("Could not record scheduled job results")
        await asyncio.sleep(900)
