"""Read-only, paired weekly cash scenarios. All amounts in integer cents."""
from decimal import Decimal
from random import Random

from app.services.outlook import money


def cents(value):
    return int(Decimal(value) * 100)


def display(value):
    return money(Decimal(value) / 100)


def compare(plan, spend, week, overrun, delay, buffer):
    weeks = plan["weeks"]
    floor = cents(buffer)
    opening = cents(plan["cash"]) - floor
    cost = cents(spend)
    inflows = [cents(w["inflow"]) for w in weeks]
    outflows = [cents(w["outflow"]) for w in weeks]

    def run(lag, surcharge, payment=cost):
        balance = opening
        path = []
        for i, expense in enumerate(outflows):
            balance -= expense
            if i >= lag:
                balance += inflows[i - lag]
            if i + 1 == week:
                balance -= (payment * (100 + surcharge) + 50) // 100
            path.append(balance)
        return path

    base = run(0, 0, payment=0)
    stressed = run(delay, overrun)
    rng = Random(817)
    lows = []
    for _ in range(1000):
        # Shared stress quantile ties slower receipts to higher project costs.
        quantile = rng.randrange(10000)
        lows.append(min(run(quantile * (delay + 1) // 10000,
                            quantile * (overrun + 1) // 10000)))
    lows.sort()
    return {
        "path": [[w["start"], display(a), display(b), display(b - a)]
                 for w, a, b in zip(weeks, base, stressed)],
        "p05": display(lows[49]), "median": display(lows[499]),
        "breach": sum(x < 0 for x in lows) / 10,
        "first": next((w["start"] for w, v in zip(weeks, stressed) if v < 0), None),
    }
