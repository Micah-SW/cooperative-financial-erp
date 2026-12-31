"""Projection of the immutable proposals and decisions, indexed by source."""

from collections import defaultdict
from datetime import date
from decimal import ROUND_DOWN, Decimal

from sqlalchemy import select

from app.models import Control


def month(d):
    return d.year * 12 + d.month - 1


async def register(db):
    rows = list(
        await db.scalars(
            select(Control)
            .where(Control.kind.in_(["trade", "trade-review"]))
            .order_by(Control.created_at.desc())
        )
    )
    decisions = {x.payload["id"]: x.payload for x in rows if x.kind == "trade-review"}
    results = {
        str(x.id): dict(
            x.payload,
            id=str(x.id),
            author=str(x.author),
            submitted=x.created_at.isoformat(),
            review=decisions.get(str(x.id)),
        )
        for x in rows
        if x.kind == "trade"
    }

    tree = defaultdict(list)
    for x in results.values():
        tree[x["parent"]].append(x)
        if x["kind"] == "Reversal" and (x["review"] or {}).get("approve"):
            results[x["parent"]]["reversed"] = True
    for budget in results.values():
        if budget["kind"] == "Budget" and (budget["review"] or {}).get("approve"):
            revisions = [r for r in tree[budget["id"]] if r["kind"] == "Revision"
                         and (r["review"] or {}).get("approve")]
            # Each revision targets a unique prior version, independent of submission order.
            replaced = {r["version"] for r in revisions}
            current = next((r for r in revisions if r["id"] not in replaced), budget)
            budget.update(cap=current["amount"], version=current["id"])
    return Register(results, tree)


class Register(dict):
    def __init__(self, rows, tree):
        super().__init__(rows)
        self.tree = tree


def approved_children(rows, item):
    return [
        x
        for x in rows.tree[item["id"]]
        if not x.get("reversed") and (x["review"] or {}).get("approve")
    ]


def accepted(rows):
    return [
        x for x in rows.values() if not x.get("reversed") and (x["review"] or {}).get("approve")
    ]


def used(rows, item, kinds):
    return sum(
        (
            Decimal(x["amount"]) * (x["months"] if x["kind"] == "Subscription" else 1)
            for x in approved_children(rows, item)
            if x["parent"] == item["id"]
            and (x["kind"] in kinds or (item["kind"] == "Budget" and x["kind"] == "Subscription"))
        ),
        Decimal(0),
    )


def schedule(rows, x):
    children = [
        r
        for r in approved_children(rows, x)
        if r["parent"] == x["id"] and r["kind"] in ("Bill", "Depreciation")
    ]
    if any(r["kind"] == "Retirement" for r in approved_children(rows, x)):
        return None
    index = len(children)
    retry = sum(1 for r in rows.tree[x["id"]] if r.get("reversed") and r["kind"] == "Bill")
    if index >= x["months"]:
        return None
    import calendar

    start = date.fromisoformat(x["effective"])
    y, m = divmod(month(start) + index, 12)
    due = date(y, m + 1, min(start.day, calendar.monthrange(y, m + 1)[1]))
    amount = Decimal(x["amount"])
    kind = "Bill"
    if x["kind"] == "Asset":
        kind = "Depreciation"
        due = due.replace(day=calendar.monthrange(y, m + 1)[1])
        net = amount - Decimal(x["residual"])
        unit = (net / x["months"]).quantize(Decimal(".01"), rounding=ROUND_DOWN)
        amount = unit if index + 1 < x["months"] else net - index * unit
    return {
        "kind": kind,
        **({"party":x["party"]} if kind == "Bill" and x.get("party") else {}),
        "parent": x["id"],
        "effective": str(due),
        "amount": str(amount),
        "reference": f"{kind[:3]}-{x['id']}-{index + 1}" + (f"-R{retry}" if retry else ""),
        "description": x["description"],
    }
