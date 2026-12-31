"""Cash movements and point-in-time observations. No posting authority."""

import itertools
from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.models import (
    Account,
    BankStatementLine,
    Control,
    Expense,
    JournalEntry,
    JournalLine,
    MaintenanceWorkOrder,
)
from app.services.controls import ZERO, lock, record, rules, today


def money(d):
    return str(d.quantize(Decimal(".01")))


def baseline(values):
    if len(values) < 3:
        return {"next_net": None, "mae": None, "tests": 0}

    def predict(seq):
        return sum(seq[-3:]) / 3

    errors = [
        abs(values[i] - predict(values[:i])) for i in range(max(3, len(values) - 12), len(values))
    ]
    return {
        "next_net": money(predict(values)),
        "mae": money(sum(errors) / len(errors)) if errors else None,
        "tests": len(errors),
    }


async def observe(db, rows):
    from app.services.trade import accepted, month, used

    day = today()
    amounts = defaultdict(lambda: ZERO)
    query = (
        select(
            JournalEntry.entry_date, func.sum(JournalLine.debit_amount - JournalLine.credit_amount)
        )
        .select_from(JournalLine)
        .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.code == "1010", JournalEntry.entry_date <= day)
        .group_by(JournalEntry.entry_date)
    )
    for dt, total in await db.execute(query):
        amounts[month(dt)] += total
    end = month(day)
    start = max(min(amounts, default=end) + 1, end - 60)
    observed = set(amounts)
    history = {f"{i // 12}-{i % 12 + 1:02}": money(amounts[i]) for i in range(start, end)}
    last_gap = max((i for i in range(start, end) if i not in observed), default=start-1)
    continuous = {k:v for i,(k,v) in enumerate(history.items(),start) if i > last_gap}
    comparison = challenger(continuous)
    if comparison and len(history) >= 48 and all(i in observed for i in range(start, end)):
        from starlette.concurrency import run_in_threadpool

        from app.services.shadow import evaluate

        comparison["neural_error"] = await run_in_threadpool(
            evaluate, [Decimal(v) for v in history.values()]
        )
    cash = sum(amounts.values(), ZERO)
    payable = collectible = committed = ZERO
    alerts = []
    invoices = []
    for r in accepted(rows):
        kind = r["kind"]
        if kind == "Commitment":
            committed += Decimal(r["amount"]) - used(rows, r, ["Bill", "Asset"])
        if kind not in ("Bill", "Asset", "Invoice"):
            continue
        balance = Decimal(r["amount"]) - used(rows, r, ["Settlement"])
        if not balance:
            continue
        if r["due"] < str(day):
            alerts.append(f"Overdue {kind} · {r['reference']} · ETB {balance}")
        if kind == "Invoice":
            invoices.append((r, balance))
            collectible += balance
        else:
            payable += balance
    matches = []
    for bank in await db.scalars(
        select(BankStatementLine)
        .where(BankStatementLine.status == "UNRECONCILED", BankStatementLine.amount > 0)
        .order_by(BankStatementLine.statement_date.desc())
        .limit(250)
    ):
        for r, balance in invoices:
            import re

            if (
                balance == bank.amount
                and r["effective"] <= str(bank.statement_date)
                and re.search(
                    r"(?<![A-Z0-9])" + re.escape(r["reference"].upper()) + r"(?![A-Z0-9])",
                    (bank.narrative or "").upper() + " " + bank.bank_reference.upper(),
                )
            ):
                matches.append(f"{bank.bank_reference} → {r['reference']} · ETB {balance}")
    repeats = Counter()
    groups = defaultdict(lambda: ZERO)
    limit = (await rules(db)).dual_limit
    expenses = list(await db.scalars(
        select(Expense).where(
            Expense.expense_date.between(day - timedelta(days=89), day),
            Expense.status.in_(["SUBMITTED", "APPROVED", "DISBURSED"]),
        )
    ))
    alerts.extend(supplier_signals(expenses,limit))
    for expense in expenses:
        key = (expense.expense_date, expense.vendor.strip().casefold())
        repeats[key, expense.amount] += 1
        if expense.amount < limit:
            groups[key] += expense.amount
    for ((dt, vendor), amount), count in repeats.items():
        if count > 1:
            alerts.append(f"{dt} · {vendor} · {count} equal vouchers of ETB {amount}")
    for (dt, vendor), total in groups.items():
        if total >= limit:
            alerts.append(f"{dt} · {vendor} · smaller vouchers together reach ETB {total}")
    for x in await db.scalars(
        select(Control).where(Control.kind == "drawer", Control.through >= day - timedelta(days=30))
    ):
        if Decimal(x.payload["variance"]):
            alerts.append(
                f"Drawer variance · {x.through} · {x.payload['reference']} · ETB {x.payload['variance']}"
            )
    return dict(
        exposures=[money(v) for _, v in invoices],
        day=str(day),
        cash=money(cash),
        payable=money(payable),
        collectible=money(collectible),
        committed=money(committed),
        headroom=money(cash - payable - committed),
        comparison=comparison,
        history=history,
        missing_months=[f"{i // 12}-{i % 12 + 1:02}" for i in range(start,end) if i not in observed],
        alerts=alerts,
        matches=matches,
        **baseline([Decimal(v) for v in continuous.values()]),
    )


async def snapshot(db):
    from app.services.trade import register

    key = "outlook:" + str(today())
    q = select(Control.id).where(Control.key == key)
    if not await db.scalar(q):
        await lock(db, exclusive=True)
        if not await db.scalar(q):
            from app.services.planning import horizons
            view = await observe(db, await register(db))
            view["model"] = "trailing-3/v1"
            view["forecasts"] = horizons(view["history"],view["missing_months"])
            await record(db,"outlook",None,view,key)
    await db.commit()


def stress(view, chance, extra):
    """Each open invoice is collected in full or delayed beyond the scenario."""
    from random import Random

    rng = Random(4172)
    start = Decimal(view["headroom"]) - extra
    paths = sorted(
        start + sum((Decimal(v) for v in view["exposures"] if rng.randrange(100) < chance), ZERO)
        for i in range(1000)
    )
    return {
        "low": money(paths[49]),
        "middle": money(paths[499]),
        "high": money(paths[949]),
        "negative": sum(x < 0 for x in paths) / 10,
    }


async def sites(db):
    from app.models import Project, Property, RentalUnit, RentInvoice

    names = {p.id: p.name for p in await db.scalars(select(Property))}
    units = []
    jobs = list(
        await db.scalars(
            select(MaintenanceWorkOrder).where(MaintenanceWorkOrder.status != "CANCELLED")
        )
    )
    rentals = defaultdict(lambda: [ZERO, ZERO, ZERO])
    now = today()
    for bill in await db.scalars(select(RentInvoice).where(RentInvoice.status != "CANCELLED")):
        total = rentals[bill.rental_unit_id]
        total[0] += bill.rent_amount
        total[1] += bill.paid_amount
        if bill.due_date < now:
            total[2] += bill.rent_amount - bill.paid_amount
    for u in await db.scalars(select(RentalUnit).order_by(RentalUnit.unit_number)):
        work = [x for x in jobs if x.rental_unit_id == u.id]
        units.append(
            {
                "site": names.get(u.property_id),"id":str(u.id),"siteId":str(u.property_id),
                "unit": u.unit_number,
                "rent": money(u.monthly_rent),
                "invoiced": money(rentals[u.id][0]),
                "collected": money(rentals[u.id][1]),
                "overdue": money(rentals[u.id][2]),
                "occupied": u.is_occupied,
                "area": str(u.floor_area_sqm or "—"),
                "open": sum(x.status != "COMPLETED" for x in work),
                "inspection": inspection(work, today()),
                "cycles": service_cycles(work, today()),
                "jobs": len(work),
            }
        )
    projects = [
        {
            "name": p.name, "id":str(p.id),
            "budget": money(p.budget),
            "spent": money(p.spent),
            "remaining": money(p.budget - p.spent),
            "late": bool(
                p.target_completion_date
                and p.target_completion_date < today()
                and not p.completion_date
            ),
        }
        for p in await db.scalars(select(Project))
    ]
    return {"units": units, "projects": projects}


def challenger(history):
    """Compare seasonal and recent-average forecasts over the same unseen months."""
    values = [Decimal(v) for v in history.values()]
    if len(values) < 24:
        return None
    tests = range(len(values) - 12, len(values))
    seasonal = sum(abs(values[i] - values[i - 12]) for i in tests) / 12
    recent = sum(abs(values[i] - sum(values[i - 3 : i]) / 3) for i in tests) / 12
    return {
        "seasonal_error": money(seasonal),
        "recent_error": money(recent),
        "seasonal_estimate": money(values[-12]),
    }


def inspection(work, day):
    dates = sorted(
        x.completed_at.date()
        for x in work
        if x.completed_at and x.status == "COMPLETED" and x.completed_at.date() <= day
    )
    if len(dates) < 3:
        return None
    from statistics import median

    gaps = [(b - a).days for a, b in itertools.pairwise(dates) if b > a]
    if len(gaps) < 2:
        return None
    return str(dates[-1] + timedelta(days=int(median(gaps))))

def supplier_signals(expenses, limit):
    """Flag rolling threshold clusters and unusually large vouchers for human review."""
    from statistics import median

    vendors = defaultdict(list)
    for row in expenses:
        vendors[" ".join(row.vendor.casefold().split())].append(row)
    for vendor, rows in vendors.items():
        window = []
        prior = []
        for row in sorted(rows, key=lambda r: (r.expense_date, str(r.id))):
            ref = row.voucher_number or str(row.id)
            if len(prior) >= 6:
                center = median(prior)
                mad = median([abs(v-center) for v in prior])
                if row.amount > center + max(4*mad,center):
                    yield f"{vendor} · {ref} · ETB {row.amount} exceeds the usual range (median ETB {center} over {len(prior)} earlier vouchers)"
            prior.append(row.amount)
            if limit * Decimal("0.8") <= row.amount < limit:
                window = [x for x in window if (row.expense_date-x.expense_date).days < 5]
                window.append(row)
                if len(window)>=2 and window[0].expense_date != row.expense_date:
                    refs = ", ".join(x.voucher_number or str(x.id) for x in window)
                    yield f"{vendor} · ETB {sum(x.amount for x in window)} in five days below individual threshold {limit} · {refs}"
                    window = []


def service_cycles(work, day):
    """Estimate recurring service by category with out-of-sample interval errors."""
    from statistics import median

    groups = defaultdict(set)
    active = set()
    for job in work:
        if job.status not in ("COMPLETED", "CANCELLED"):
            active.add(job.category)
        elif job.status == "COMPLETED" and job.completed_at and job.completed_at.date() <= day:
            groups[job.category].add(job.completed_at.date())
    cycles = []
    for category, dates in groups.items():
        if len(dates) < 4 or category in active:
            continue
        gaps = [(b - a).days for a, b in itertools.pairwise(sorted(dates))][-12:]
        errors = [abs(gaps[i] - int(median(gaps[:i]))) for i in range(2, len(gaps))]
        interval = int(median(gaps))
        due = max(dates) + timedelta(days=interval)
        cycles.append(dict(category=category, due=str(due), days=(due-day).days,
                           interval=interval, tests=len(errors), mae=round(sum(errors)/len(errors), 1)))
    return sorted(cycles, key=lambda x: (x["days"], x["category"]))
