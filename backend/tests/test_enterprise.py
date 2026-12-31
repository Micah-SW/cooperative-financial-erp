import pytest
from sqlalchemy import select

from app.models import BankAccount, JournalEntry
from app.services.controls import today

ROOT = "/api/v1/enterprise"


@pytest.mark.asyncio
async def test_trade(
    client,
    db_session,
    officer_headers,
    treasurer_headers,
    admin_headers,
    seeded_accounts,
    viewer_headers,
):
    bank = BankAccount(bank_name="Bank", account_number="12345", account_holder="Test", branch="HQ")
    db_session.add(bank)
    await db_session.flush()
    bid = str(bank.id)
    assert (await client.get(ROOT, headers=viewer_headers)).status_code == 403

    async def submit(kind, ref, value, **kw):
        body = dict(
            kind=kind,
            reference=ref,
            amount=value,
            description="New item",
            effective="2024-01-01",
            due="2024-12-31",
            **kw,
        )
        assert (await client.post(ROOT, headers=admin_headers, json=body)).status_code == 403
        r = await client.post(ROOT, headers=officer_headers, json=body)
        assert r.status_code == 200, r.text
        assert (await client.post(ROOT, headers=officer_headers, json=body)).status_code == 409
        return r.json()["id"]

    async def accept(key, status=200):
        url = ROOT + "/review/" + key
        body = {"approve": True, "reason": "Checked evidence"}
        assert (await client.post(url, headers=officer_headers, json=body)).status_code == 403
        r = await client.post(url, headers=treasurer_headers, json=body)
        assert r.status_code == status, r.text
        assert (await client.post(url, headers=treasurer_headers, json=body)).status_code == 409

    await accept(await submit("Opening", "OP", "500", bank=bid))
    period = dict(start="2023-12-31", end="2024-01-01", basis="restated")
    url = "/api/v1/field/replay"
    restated = (await client.post(url, json=period, headers=treasurer_headers)).json()
    assert restated["differences"] == ["0.00","0.00"]
    assert next(r for r in restated["rows"] if r[0]=="1010")[3:] == ["0.00","500.00","500.00"]
    assert (await client.post(url, json=period, headers=viewer_headers)).status_code == 403
    actual = await client.post(url, json=dict(period,basis="recorded"), headers=treasurer_headers)
    assert actual.json()["rows"] == []
    assert (await client.post(url, json=dict(period,end="2023-01-01"),headers=treasurer_headers)).status_code == 409
    budget = await submit("Budget", "FY", "100")
    await accept(budget)
    asset = await submit("Asset", "PC", "100", parent=budget, months=3)
    other = await submit("Bill", "BO", "50", parent=budget)
    await accept(asset)
    await accept(other, 409)
    await accept(await submit("Settlement", "TX", "90", bank=bid, parent=asset))
    for amount in ("33.33", "33.33", "33.34"):
        res = (await client.get(ROOT, headers=treasurer_headers)).json()
        item = res["agenda"][0]
        assert item["amount"] == amount
        r = await client.post(ROOT, headers=officer_headers, json=item)
        await accept(r.json()["id"])
    assert len(list(await db_session.scalars(select(JournalEntry)))) == 6
    entry = await db_session.scalar(
        select(JournalEntry).where(JournalEntry.description.like("Asset PC%"))
    )
    trace = await client.get("/api/v1/executive/trace/" + str(entry.id), headers=treasurer_headers)
    assert trace.json()["approvals"][0][0] == "Asset", trace.text
    assert len(trace.json()["evidence"]) >= 5
    graph = trace.json()["network"]
    assert not graph["partial"]
    assert graph["nodes"][0]["kind"] == "Asset"
    assert {"TX", "FY"}.issubset({n["reference"] for n in graph["nodes"]})
    assert "BO" not in {n["reference"] for n in graph["nodes"]}
    pack = await client.get(
        "/api/v1/executive/audit-pack?start=2024-01-01&end=2024-03-31", headers=treasurer_headers
    )
    assert pack.status_code == 200
    outlook = (await client.get(ROOT + "/outlook", headers=treasurer_headers)).json()
    assert outlook["cash"] == "410.00" and outlook["payable"] == "10.00"
    invoice = await submit("Invoice", "INV01", "123", party="C01 Example")
    await accept(invoice)
    payment = await submit("Settlement", "PAY01", "12", bank=bid, parent=invoice)
    await accept(payment)
    outlook = (await client.get(ROOT + "/outlook", headers=treasurer_headers)).json()
    assert outlook["cash"] == "422.00" and outlook["collectible"] == "111.00"
    path = "/api/v1/field/statements"
    assert (await client.get(path,headers=viewer_headers)).status_code == 403
    groups = (await client.get(path,headers=treasurer_headers)).json()["groups"]
    customer = next(g for g in groups if g["party"]=="C01 Example")
    assert customer["paid"]=="12.00" and customer["balance"]=="111.00"
    assert customer["aging"][-1]=="111.00"
    assert customer["items"][0]["settlements"][0][0]=="PAY01"
    for source, value, status in [
        (invoice, "123", 409),
        (payment, "12", 200),
        (payment, "12", 409),
    ]:
        r = await client.post(
            ROOT,
            headers=officer_headers,
            json={
                "kind": "Reversal",
                "description": "Documented correction",
                "reference": "REV01" if status == 200 else "REV02",
                "amount": value,
                "parent": source,
                "effective": str(today()),
            },
        )
        assert r.status_code == status, r.text
        if status == 200:
            await accept(r.json()["id"])
    outlook = (await client.get(ROOT + "/outlook", headers=treasurer_headers)).json()
    assert outlook["cash"] == "410.00" and outlook["collectible"] == "123.00"
    await accept(await submit("Subscription", "SUB01", "55", months=1))
    agenda = (await client.get(ROOT, headers=treasurer_headers)).json()["agenda"]
    assert agenda[0]["kind"] == "Bill"
    r = await client.post(ROOT, headers=officer_headers, json=dict(**agenda[0], due="2024-01-31"))
    bill_id = r.json()["id"]
    await accept(bill_id)
    assert not (await client.get(ROOT, headers=treasurer_headers)).json()["agenda"]
    for kind, ref, source, amount, dep in [("Reversal","COR01",bill_id,"55","0"),
                                            ("Retirement","RET01",asset,"100","100")]:
        result = await client.post(ROOT, headers=officer_headers,json={
            "kind":kind,"reference":ref,"parent":source,"description":"Documented correction",
            "amount":amount,"effective":str(today()),"residual":dep})
        assert result.status_code==200,result.text
        await accept(result.json()["id"])
    state=(await client.get(ROOT,headers=treasurer_headers)).json()
    assert next(x for x in state["rows"] if x["id"]==asset)["retired"]
    assert state["agenda"][0]["reference"].endswith("-R1")
    replacement = await client.post(ROOT,headers=officer_headers,json=dict(**state["agenda"][0],due="2024-01-31"))
    await accept(replacement.json()["id"])


@pytest.mark.asyncio
async def test_monitoring(
    client, admin_headers, auditor_headers, member_headers, cashier_headers, db_session
):
    from app.services.outlook import snapshot

    await snapshot(db_session)
    await snapshot(db_session)
    for path in ("/outlook", "/history", "/sites", "/operations"):
        result = await client.get(ROOT + path, headers=auditor_headers)
        assert result.status_code == 200, result.text
        if path == "/history":
            assert len(result.json()) == 1
        assert (await client.get(ROOT + path, headers=member_headers)).status_code == 403
    for kind, ref, v, expected in [
        ("Float", "AB", 20, 200),
        ("Received", "AB", 30, 409),
        ("Paid", "CD", 10, 200),
        ("Count", "EF", 9, 200),
        ("Paid", "GG", 1, 409),
    ]:
        r = await client.post(
            ROOT + "/drawer",
            headers=cashier_headers,
            json={"kind": kind, "reference": ref, "amount": v},
        )
        assert r.status_code == expected, r.text
        if kind == "Count":
            assert r.json()["variance"] == "-1"
    res = await client.get(ROOT + "/outlook", headers=admin_headers)
    assert res.json()["alerts"]
    res = await client.post(
        ROOT + "/stress", headers=auditor_headers, json={"chance": 90, "extra": 10}
    )
    assert res.json()["negative"] == 100


@pytest.mark.asyncio
async def test_assignment(client, admin_headers, officer_headers, member_headers, cashier_headers):
    async def get(h):
        return (await client.get(ROOT + "/work", headers=h)).json()

    people = (await get(admin_headers))["people"]
    person = next(x for x in people if x["role"] == "MEMBER")
    r = await client.post(
        ROOT + "/work",
        headers=officer_headers,
        json={
            "queue": "Membership",
            "recipient": person["id"],
            "subject": "Confirm application",
            "due": str(today()),
        },
    )
    assert r.status_code == 200, r.text
    assert not (await get(cashier_headers))["tasks"]
    item = (await get(member_headers))["tasks"][0]
    for h, status in [(admin_headers, 409), (member_headers, 200), (member_headers, 409)]:
        r = await client.post(ROOT + "/work/" + item["id"], headers=h, json={"text": "Confirmed"})
        assert r.status_code == status, r.text
    assert (await get(admin_headers))["tasks"][0]["reply"] == "Confirmed"


def test_predictions():
    from decimal import Decimal

    from app.services.outlook import baseline, challenger, stress

    assert baseline([Decimal(i) for i in range(5)])["mae"] == "2.00"
    assert challenger({k: str(k % 12) for k in range(24)})["seasonal_error"] == "0.00"
    view = {"headroom": "-10", "exposures": ["20", "5"]}
    assert stress(view, 100, 0)["middle"] == "15.00"
    assert stress(view, 0, 0)["negative"] == 100
    assert stress(view, 55, 0) == stress(view, 55, 0)


def test_shadow_benchmark():
    from decimal import Decimal

    from app.services.shadow import evaluate

    series = [Decimal(i % 12) for i in range(48)]
    assert evaluate(series[:-1]) is None
    assert evaluate(series) == evaluate(series)
    assert Decimal(evaluate(series)) >= 0
    assert evaluate([Decimal(0)] * 48) is None


def test_inspection_uses_completed_work_only():
    from datetime import date, datetime
    from types import SimpleNamespace

    from app.services.outlook import inspection

    work = [
        SimpleNamespace(completed_at=datetime(2025, 1, d), status="COMPLETED")
        for d in (1, 6, 11, 23)
    ]
    assert inspection(work[:2], date(2025, 1, 11)) is None
    assert inspection(work, date(2025, 1, 11)) == "2025-01-16"


def test_subscription_month_end():
    from app.services.trade import Register, schedule

    item = {
        "id": "sub",
        "kind": "Subscription",
        "effective": "2024-01-31",
        "months": 3,
        "amount": "5.00",
        "description": "Service",
    }
    bill = {"kind": "Bill", "parent": "sub", "review": {"approve": True}}
    rows = Register({}, {"sub": [bill]})
    assert schedule(rows, item)["effective"] == "2024-02-29"
    rows.tree["sub"].append(bill)
    assert schedule(rows, item)["effective"] == "2024-03-31"


@pytest.mark.asyncio
async def test_cash_review(
    client,
    db_session,
    seeded_accounts,
    admin_user,
    treasurer_user,
    treasurer_headers,
    cashier_headers,
    auditor_headers,
    member_headers,
):
    from sqlalchemy import func

    from app.schemas.ledger import JournalEntryCreate, JournalLineInput
    from app.services.controls import record
    from app.services.ledger_service import ledger_service

    path = ROOT + "/drawer"

    async def post(actor, ref):
        data = JournalEntryCreate(
            entry_date=today(),
            reference_type="GENERAL",
            description="Cash receipt " + ref,
            idempotency_key="cash-review-" + ref,
            lines=[
                JournalLineInput(account_code="1010", debit="15.50", credit="0"),
                JournalLineInput(account_code="5010", debit="0", credit="15.50"),
            ],
        )
        entry = await ledger_service.post_journal_entry(db_session, data, user_id=actor.id)
        await db_session.commit()
        return entry

    entry = await post(admin_user, "original")
    await post(treasurer_user, "self")

    async def items(headers=treasurer_headers):
        res = await client.get(path, headers=headers)
        assert res.status_code == 200, res.text
        return {r["reference"]: r for r in res.json()}

    async def cash(kind, ref, amount):
        r = await client.post(
            path, headers=cashier_headers, json={"kind": kind, "reference": ref, "amount": amount}
        )
        assert r.status_code == 200, r.text

    await cash("Float", "OP", "10")
    await cash("Received", "AB", "15.50")
    await cash("Received", "CD", "15.50")
    await cash("Paid", "EF", "15.50")
    assert (await items())["AB"]["review"]["status"] == "Awaiting count"
    await cash("Count", "CL", "25.50")
    assert (await client.get(path, headers=member_headers)).status_code == 403
    assert (await items(cashier_headers))["AB"]["review"] is None
    rows = await items()
    assert not rows["EF"]["review"]["choices"]
    (choice,) = rows["AB"]["review"]["choices"]
    assert choice["journal"] == str(entry.id)
    body = {"action": "match", "line": choice["line"], "reason": "Receipt AB-123"}

    async def review(ref, code, headers=treasurer_headers):
        res = await client.post(
            path + "/" + rows[ref]["id"] + "/review", headers=headers, json=body
        )
        assert res.status_code == code, res.text
        return res.json()

    for actor in (auditor_headers, cashier_headers, member_headers):
        await review("AB", 403, actor)
    await review("OP", 409)
    await review("EF", 409)
    second = await post(admin_user, "second")
    extra = next(
        c for c in (await items())["AB"]["review"]["choices"] if c["journal"] == str(second.id)
    )
    body.update(additional_movements={rows["CD"]["id"]: None})
    await review("AB", 409)
    body.update(additional_lines=[choice["line"]])
    await review("AB", 409)
    body.update(additional_lines=[extra["line"]])
    group = await review("AB", 200)
    assert (await items())["CD"]["review"]["status"] == "Matched"
    body.pop("additional_lines")
    body.pop("additional_movements")
    body.update(action="release", previous=group["id"])
    reset = await review("AB", 200)
    assert (await items())["CD"]["review"]["status"] == "Unmatched"
    body.update(action="match", previous=reset["id"])
    matched = await review("AB", 200)
    await review("AB", 409)
    await review("CD", 409)
    assert (await items(auditor_headers))["AB"]["review"]["status"] == "Matched"
    body.update(action="release", previous=matched["id"], reason="Wrong receipt selected")
    released = await review("AB", 200)
    await review("AB", 409)
    body.update(action="match", previous=released["id"])
    await review("AB", 200)
    assert await db_session.scalar(select(func.count()).select_from(JournalEntry)) == 3
    await ledger_service.reverse_journal_entry(
        db_session,
        original_entry_id=entry.id,
        reason="Incorrect posting",
        reversed_by=admin_user.id,
    )
    await db_session.commit()
    final = (await items())["AB"]["review"]
    assert final["status"] == "Reversed" and len(final["history"]) == 5
    await record(db_session, "close", admin_user.id, {}, "test-close", today())
    await db_session.commit()
    body.update(action="release", previous=final["history"][-1]["id"])
    response = await client.post(
        path + "/" + rows["AB"]["id"] + "/review", json=body, headers=treasurer_headers
    )
    assert response.status_code in (400, 409, 422) and "closed" in response.text.lower()
