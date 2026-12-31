"""Planning calculations on approved data. Never changes account balances."""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.models import (
    Account,
    ContractorRetention,
    Control,
    Expense,
    Fund,
    JournalEntry,
    JournalLine,
    Lease,
    MemberSettlement,
    RentInvoice,
)
from app.services.controls import ZERO, today
from app.services.outlook import money, observe
from app.services.trade import accepted, month, register, used


def horizons(history, missing=()):
    keys = sorted(history)
    if set(keys[-3:]).intersection(missing):
        return []
    values = [Decimal(history[k]) for k in keys]
    if len(values) < 3:
        return []
    output = []
    for h in (1, 3, 6, 12):

        def estimate(j, h=h):
            return sum(values[j - 3 : j]) * h / 3

        errors = [
            abs(estimate(i) - sum(values[i : i + h]))
            for i in range(max(3, len(values) - h - 11), len(values) - h + 1)
            if not set(keys[i-3:i+h]).intersection(missing)
        ]
        estimate_now = estimate(len(values))
        # Historical miss envelope, not a probability interval.
        spread = max(errors) if len(errors) >= 6 else None
        output.append(
            {
                "months": h,
                "change": money(estimate_now),
                "range": [money(estimate_now-spread), money(estimate_now+spread)] if spread is not None else None,
                "tests": len(errors),
                "mae": money(sum(errors) / len(errors)) if errors else None,
            }
        )
    return output


async def liquidity(db, delay, collection, vacancy, extra, buffer):
    rows = await register(db)
    view = await observe(db, rows)
    now = today()
    weeks = [
        {"start": str(now + timedelta(weeks=i)), "inflow": ZERO, "outflow": ZERO, "items": []}
        for i in range(13)
    ]

    def apply(day, value, reason, income=False):
        if value <= 0:
            return
        k = max(0, (day - now).days)
        if income:
            k += delay
            value = (value * collection / 100).quantize(Decimal(".01"))
        if k >= 91:
            return
        w = weeks[k // 7]
        w["inflow" if income else "outflow"] += value
        w["items"].append([reason, money(value), "In" if income else "Out"])

    from datetime import date

    for x in accepted(rows):
        if x["kind"] in ("Bill", "Invoice", "Asset", "Commitment"):
            remains = Decimal(x["amount"]) - used(
                rows, x, ["Bill", "Asset"] if x["kind"] == "Commitment" else ["Settlement"]
            )
            apply(
                date.fromisoformat(x["due"] or x["effective"]),
                remains,
                x["kind"] + " " + x["reference"],
                x["kind"] == "Invoice",
            )
    for x in await db.scalars(select(Expense).where(Expense.status == "APPROVED")):
        apply(x.expense_date, x.amount, "Voucher " + (x.voucher_number or x.vendor))
    for x in await db.scalars(
        select(MemberSettlement).where(MemberSettlement.status.in_(["APPROVED", "PARTIALLY_PAID"]))
    ):
        apply(now, x.total_approved_amount - x.paid_amount, "Member settlement")
    for x in await db.scalars(
        select(ContractorRetention).where(ContractorRetention.status == "HELD")
    ):
        apply(x.release_due_date or now, x.retention_amount, "Retention")
    billed = set()
    for x in await db.scalars(select(RentInvoice).where(RentInvoice.status != "CANCELLED")):
        billed.add((x.lease_id, x.period_label))
        apply(x.due_date, x.rent_amount - x.paid_amount, "Rent " + x.invoice_number, True)
    for l in await db.scalars(select(Lease).where(Lease.status == "ACTIVE")):
        for offset in range(1, 5):
            y, m = divmod(month(now) + offset, 12)
            day = date(y, m + 1, 1)
            if (
                day < l.lease_start
                or (l.lease_end and day > l.lease_end)
                or (l.id, str(day)[:7]) in billed
            ):
                continue
            apply(
                day,
                l.monthly_rent * (100 - vacancy) / 100,
                "Projected rent " + l.lease_number,
                True,
            )
    apply(now, extra, "Additional spending")
    cash = Decimal(view["cash"])
    for w in weeks:
        cash += w["inflow"] - w["outflow"]
        w.update(
            closing=money(cash),
            available=money(cash - buffer),
            inflow=money(w["inflow"]),
            outflow=money(w["outflow"]),
        )
    restricted = {}
    for name, amount in await db.execute(
        select(Account.name, func.sum(JournalLine.credit_amount - JournalLine.debit_amount))
        .select_from(JournalLine)
        .join(Account, Account.id == JournalLine.account_id)
        .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
        .where(Account.code.in_(["2010", "2030", "2040", "2090"]), JournalEntry.entry_date <= now)
        .group_by(Account.name)
    ):
        restricted[name] = money(amount)
    restricted["Reserve funds"] = money(
        await db.scalar(select(func.sum(Fund.current_balance)).where(Fund.fund_type == "RESERVE"))
        or ZERO
    )
    saved = list(
        await db.scalars(
            select(Control)
            .where(Control.kind == "outlook")
            .order_by(Control.through.desc())
            .limit(730)
        )
    )
    actuals = recorded_errors(saved,view["history"],view.get("missing_months",[]))
    return {
        "performance": await performance(db, now),
        "weeks": weeks,
        "cash": view["cash"],
        "restricted": restricted,
        "horizons": horizons(view["history"],view.get("missing_months", [])),
        "gaps": view.get("missing_months",[]),
        "actuals": actuals,
    }


def recorded_errors(saved, history, missing):
    scored = []
    # Evaluate the first recorded estimate for each origin month and horizon.
    seen = set()
    for row in sorted(saved,key=lambda x:x.through):
        model = row.payload.get("model","legacy")
        predictions = row.payload.get("forecasts")
        if predictions is None:
            predictions = [{"months":1,"change":row.payload.get("next_net")}]
        for point in predictions:
            h = point["months"]
            origin = month(row.through)
            if (origin,h,model) in seen or point["change"] is None:
                continue
            seen.add((origin,h,model))
            keys = [f"{i//12}-{i%12+1:02}" for i in range(origin,origin+h)]
            if any(k not in history or k in missing for k in keys):
                continue
            actual = sum(Decimal(history[k]) for k in keys)
            predicted = Decimal(point["change"])
            scored.append([str(row.through),model,str(h),money(predicted),money(actual),money(abs(predicted-actual))])
    return scored[::-1]


async def performance(db, day):
    """Use only complete calendar months and preserve gaps for each ledger class."""
    from datetime import date

    end = month(day)
    start = end - 60
    year, m = divmod(start, 12)
    query = (select(JournalEntry.entry_date, Account.account_type,
                    func.sum(JournalLine.credit_amount - JournalLine.debit_amount))
             .select_from(JournalLine)
             .join(Account, Account.id == JournalLine.account_id)
             .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
             .where(JournalEntry.entry_date >= date(year, m+1, 1),
                    JournalEntry.entry_date < day.replace(day=1),
                    Account.account_type.in_(["REVENUE", "EXPENSE"]))
             .group_by(JournalEntry.entry_date, Account.account_type))
    values = {"Revenue": {}, "Expenses": {}}
    for dt, kind, net in await db.execute(query):
        row = values["Revenue" if kind == "REVENUE" else "Expenses"]
        k = month(dt)
        row[k] = row.get(k, ZERO) + (net if kind == "REVENUE" else -net)
    rev, costs = values.values()
    values["Surplus"] = {k: rev[k]-costs[k] for k in rev.keys() & costs.keys()}
    result = {}
    for name, data in values.items():
        keys = {k:f"{k//12}-{k%12+1:02}" for k in range(start, end)}
        gaps = [v for k,v in keys.items() if k not in data]
        series = {v: data.get(k, ZERO) for k,v in keys.items()}
        result[name] = {"months": len(data), "recent_gaps": [v for v in list(keys.values())[-3:] if v in gaps],
                        "points": horizons(series, gaps)}
    return result
