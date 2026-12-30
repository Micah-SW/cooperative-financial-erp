"""Read-only comparison of physical cash movements with posted cash-control lines."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.models import Account, Control, JournalEntry, JournalLine
from app.services.controls import closed_through


async def reconcile_day(db, day, reviewer):
    records = list(
        await db.scalars(
            select(Control)
            .where(Control.through == day, Control.kind.in_(["drawer", "drawer_review"]))
            .order_by(Control.created_at, Control.id)
        )
    )
    counted = {r.author for r in records if r.kind == "drawer" and r.payload["kind"] == "Count"}
    history = {}
    for r in records:
        if r.kind == "drawer_review":
            history.setdefault(r.payload["movement"], []).append(
                {
                    **r.payload,
                    "reviewer": str(r.author),
                    "time": r.created_at.isoformat(),
                    "id": str(r.id),
                }
            )
    cutoff = await closed_through(db)
    sealed = bool(cutoff and day <= cutoff)
    active = {k: v[-1] for k, v in history.items() if v[-1]["action"] == "match"}
    used = {line for v in active.values() for line in v.get("lines", [v["line"]])}
    reversal = aliased(JournalEntry)
    query = (
        select(JournalLine, JournalEntry)
        .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(
            JournalEntry.entry_date == day,
            JournalEntry.reversal_of_entry_id.is_(None),
            ~select(reversal.id).where(reversal.reversal_of_entry_id == JournalEntry.id).exists(),
            Account.code == "1010",
            JournalLine.bank_account_id.is_(None),
        )
    )
    available = {}
    valid = set()
    for line, entry in await db.execute(query):
        key = str(line.id)
        valid.add(key)
        if key in used or entry.created_by == reviewer:
            continue
        amount = line.debit_amount - line.credit_amount
        available.setdefault(amount, []).append(
            {
                "line": key,
                "amount": str(amount),
                "journal": str(entry.id),
                "number": line.line_no,
                "description": entry.description,
            }
        )

    result = {}
    for row in records:
        if row.kind != "drawer" or row.payload["kind"] not in ("Paid", "Received"):
            continue
        key = str(row.id)
        choices = []
        if key in active:
            match = active[key]
            status = (
                "Matched" if valid.issuperset(match.get("lines", [match["line"]])) else "Reversed"
            )
        elif row.author not in counted:
            status = "Awaiting count"
        else:
            status = "Unmatched"
            if not sealed and reviewer != row.author:
                choices = available.get(Decimal(row.payload["delta"]), [])
        result[key] = {
            "status": status,
            "sealed": sealed,
            "choices": choices,
            "history": history.get(key, []),
        }
    if result and not sealed:
        next(iter(result.values()))["available"] = [
            c for group in available.values() for c in group
        ]
    return result
