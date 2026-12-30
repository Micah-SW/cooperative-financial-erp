"""Fictional cash rehearsal. No ORM, banking, official documents or posting access."""

from decimal import Decimal, ROUND_HALF_UP
from calendar import monthrange
from datetime import date, timedelta
from pydantic import BaseModel, Field, ConfigDict
from app.services.controls import ZERO, Rules


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: int = Field(default=2026, ge=1900, le=2200)
    months: int = Field(default=12, ge=1, le=12)
    members: int = Field(default=60, ge=1, le=500)
    collection_percent: int = Field(default=95, ge=0, le=100)
    occupied_units: int = Field(default=5, ge=0, le=6)
    rent_per_unit: Decimal = Field(default=Decimal("4500"), ge=0, max_digits=12, decimal_places=2)
    monthly_cost: Decimal = Field(default=Decimal("12000"), ge=0, max_digits=12, decimal_places=2)
    opening_capital: Decimal = Field(
        default=Decimal("150000"), ge=0, max_digits=12, decimal_places=2
    )
    collection_delay_days: int = Field(default=0, ge=0, le=90)
    overrun_percent: Decimal = Field(default=ZERO, ge=0, le=200, decimal_places=2)
    construction: Decimal = Field(default=Decimal("75000"), ge=0, max_digits=12, decimal_places=2)


def simulate(s: Scenario, rules: Rules):
    def fmt(n):
        return f"{n:.2f}"

    cost = (s.construction * (1 + s.overrun_percent / 100)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    cash = s.opening_capital
    dues = rules.refundable + rules.operating
    paid = s.members * s.collection_percent // 100
    missed = refundable = ZERO
    margin = paid * rules.operating + s.occupied_units * s.rent_per_unit - s.monthly_cost
    results, ledger, receipts, applications = [], [], [], []

    def line(day, ref, account, dr=ZERO, cr=ZERO):
        if dr or cr:
            ledger.append([day, ref, account, fmt(dr), fmt(cr)])

    first = f"{s.year}-01-01"
    line(first, "SIM-OPEN", "1010", cash)
    line(first, "SIM-OPEN", "3010", cr=cash)
    for i in range(s.members):
        applications.append(
            [f"SIM-{i + 1:04}", f"Sample member {i + 1}", first, "SIMULATED", fmt(dues)]
        )
    low = cash
    for m in range(1, s.months + 1):
        period = f"{s.year}-{m:02}"
        day = f"{period}-{min(rules.due_day, monthrange(s.year, m)[1]):02}"
        for i in range(paid):
            member = applications[(i + m - 1) % s.members][0]
            ref = f"SIM-{period}-{i + 1:04}"
            receipts.append(
                [day, ref, member, fmt(rules.refundable), fmt(rules.operating), fmt(dues)]
            )
            line(day, ref, "1010", dues)
            line(day, ref, "2010", cr=rules.refundable)
            line(day, ref, "4010", cr=rules.operating)
        rent = s.occupied_units * s.rent_per_unit
        build = cost if m == 1 else ZERO
        for tag, amount, debit, credit in [
            ("RENT", rent, "1010", "4020"),
            ("COST", s.monthly_cost, "5010", "1010"),
            ("BUILD", build, "1050", "1010"),
        ]:
            line(day, f"SIM-{tag}-{period}", debit, amount)
            line(day, f"SIM-{tag}-{period}", credit, cr=amount)
        missed += (s.members - paid) * dues
        refundable += paid * rules.refundable
        cash += margin + paid * rules.refundable - build
        low = min(low, cash)
        results.append(
            [
                period,
                paid,
                fmt(paid * dues),
                fmt(rent),
                fmt(s.monthly_cost),
                fmt(build),
                fmt(missed),
                fmt(margin),
                fmt(cash),
                fmt(cash - refundable),
            ]
        )
    reserve = min(
        max(ZERO, margin * s.months) * rules.reserve_percent / 100,
        s.opening_capital * rules.reserve_cap_percent / 100,
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # A separate liquidity stress test, with cash collected later than the due date.
    weeks = []
    running = s.opening_capital
    first_day = date(s.year, 1, 1)
    for i in range(13):
        start = first_day + timedelta(days=7 * i)
        end = start + timedelta(days=6)
        collected = outgoing = ZERO
        for m in range(1, 4):
            due = date(s.year, m, min(rules.due_day, monthrange(s.year, m)[1]))
            if start <= due + timedelta(days=s.collection_delay_days) <= end:
                collected += paid * dues + s.occupied_units * s.rent_per_unit
            if start <= date(s.year, m, 1) <= end:
                outgoing += s.monthly_cost + (cost if m == 1 else ZERO)
        running += collected - outgoing
        weeks.append([i + 1, str(start), str(end), fmt(collected), fmt(outgoing), fmt(running)])
    return dict(
        weekly=weeks,
        monthly=results,
        ledger=ledger,
        receipts=receipts,
        applications=applications,
        reserve=fmt(reserve),
        minimum=fmt(low),
        rules=rules.model_dump(mode="json"),
        assumptions=s.model_dump(mode="json"),
    )
