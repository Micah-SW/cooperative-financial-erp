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


def horizons(history):
    values = [Decimal(history[k]) for k in sorted(history)]
    if len(values) < 3:
        return []
    output = []
    for h in (1, 3, 12):

        def estimate(j, h=h):
            return sum(values[j - 3 : j]) * h / 3

        errors = [
            abs(estimate(i) - sum(values[i : i + h]))
            for i in range(max(3, len(values) - h - 11), len(values) - h + 1)
        ]
        output.append(
            {
                "months": h,
                "change": money(estimate(len(values))),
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
    actuals = []
    saved = list(
        await db.scalars(
            select(Control)
            .where(Control.kind == "outlook")
            .order_by(Control.through.desc())
            .limit(730)
        )
    )
    seen = set()
    for x in saved:
        key = str(x.through)[:7]
        if x.payload.get("next_net") and key in view["history"] and key not in seen:
            seen.add(key)
            actual = view["history"][key]
            actuals.append(
                [
                    key,
                    x.payload["next_net"],
                    actual,
                    money(abs(Decimal(actual) - Decimal(x.payload["next_net"]))),
                ]
            )
    return {
        "weeks": weeks,
        "cash": view["cash"],
        "restricted": restricted,
        "horizons": horizons(view["history"]),
        "actuals": actuals,
    }
