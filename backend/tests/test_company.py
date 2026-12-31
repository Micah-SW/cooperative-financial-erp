from datetime import date

import pytest

from app.services.outlook import observe
from app.services.trade import register
from tests.company_fixture import populate


@pytest.mark.asyncio
async def test_fixture(db_session):
    result = await populate(db_session, "TestingSample42!", date(2025, 4, 1), months=3, size=32)
    assert result["members"] == 32 and result["rentals"] == 28
    v = await observe(db_session, await register(db_session))
    assert result["cash"].replace(",", "") == v["cash"]
    with pytest.raises(RuntimeError, match="empty"):
        await populate(db_session, "TestingSample42!", date(2025, 4, 1))


@pytest.mark.asyncio
async def test_workspace(
    db_session, client, officer_headers, treasurer_headers, member_headers, auditor_headers
):
    from app.services.controls import today

    root = "/api/v1/field/"
    await populate(db_session, "TestingSample42!", today(), months=3, size=32)

    async def post(url, data, h=officer_headers, status=200):
        r = await client.post(root + url, headers=h, json=data)
        assert r.status_code == status, r.text
        return r.json()

    forecast = await post("liquidity", {})
    assert len(forecast["weeks"]) == 13
    assert set(forecast["performance"]) == {"Revenue", "Expenses", "Surplus"}
    assert forecast["performance"]["Revenue"]["months"] > 0
    await post("liquidity", {}, member_headers, 403)
    for name in [
        "net result",
        "assets",
        "liabilities",
        "balance sheet",
        "cash flow",
        "revenue",
        "expenses",
        "surplus",
    ]:
        assert (await post("report", {"text": "Show " + name + " last month"}))["lines"]
    compared = await post("report", {"text":"Why did expenses change last month?"})
    assert compared["lines"][-1][1] == "Expenses"
    await post("report", {"text":"Compare revenue 2026-01 with 2026-02"}, status=409)
    await post("report", {"text": "make a payment"}, status=409)
    assert len((await client.get(root + "timeline", headers=auditor_headers)).json()) == 3
    plans = (await client.get(root + "plans", headers=officer_headers)).json()
    a, b = list(plans["layout"])[:2]
    layout = {"floor": "new", "row": 1, "column": 1, "width": 3, "height": 3}
    await post("units/" + a, dict(**layout, version=plans["layout"][a]["version"]))
    await post("units/" + b, dict(**layout, version=plans["layout"][b]["version"]), status=409)
    await post("units/" + a, dict(**layout, version=plans["layout"][a]["version"]), status=409)
    q = (await client.get(root + "requests", headers=officer_headers)).json()
    for kind in ["Tenant", "Contractor", "Technician"]:
        opt = next(x for x in q["options"] if x["kind"] == kind)
        ticket = await post("requests", dict(**opt, subject="Send an update"))
        key = ticket["id"]
        await post("issue/" + key, {}, officer_headers, 403)
        secret = await post("issue/" + key, {}, treasurer_headers)
        cred = dict(**ticket, **secret)
        await post("access", {"id": key, "token": "x" * 43}, {}, 404)
        page = await post("access", cred, {})
        assert page["kind"] == kind and "target" not in page
        assert not page["columns"]
        if kind != "Technician":
            extra = await post("requests", dict(**opt, subject="Check statement", detailed=True))
            auth = await post("issue/" + extra["id"], {}, treasurer_headers)
            statement = await post("access", dict(**extra, **auth), {})
            assert ("Balance" if kind == "Tenant" else "Retention") in statement["columns"]
            await post("access", dict(**extra, **auth, reply={"text":"Done","inspection":"Unsafe"}), {}, 409)
            await post("resolve/" + extra["id"], {"text":"revoke"})
            await post("access", dict(**extra, **auth), {}, 404)
        if kind != "Contractor":
            await post("access", dict(**cred, reply={"text": "Request complete", "inspection":"Parts needed" if kind=="Technician" else None}), {})
        await post("resolve/" + key, {"text": "reviewed"})
        await post("access", cred, {}, 404)
    assert (await client.get(root + "requests", headers=member_headers)).status_code == 403


@pytest.mark.asyncio
async def test_history_and_route(
    db_session, client, officer_headers, treasurer_headers, admin_headers, member_headers
):
    from sqlalchemy import select

    from app.models import BankAccount, Contribution, Control, Review
    from app.services.controls import today

    await populate(db_session, "TestingSample42!", today(), months=2, size=32)
    url = "/api/v1/onboarding"
    assert (await client.get(url, headers=member_headers)).status_code == 403
    bank = str(await db_session.scalar(select(BankAccount.id)))
    body = {
        "reference": "CSV-01",
        "bank": bank,
        "control_total": "350.00",
        "content": f"member,date,refundable,operating,reference\nSIM-0001,{today()},300.00,50,HISTORY-01",
    }
    r = await client.post(url + "/history", headers=officer_headers, json=body)
    assert r.status_code == 200, r.text
    assert not await db_session.scalar(select(Control.id).where(Control.kind == "cutover"))
    body["preview"] = False
    r = await client.post(url + "/history", headers=officer_headers, json=body)
    assert r.status_code == 200, r.text
    state = (await client.get(url, headers=treasurer_headers)).json()
    key = state["batches"][0]["id"]
    for h, status in [(officer_headers, 403), (treasurer_headers, 200), (treasurer_headers, 409)]:
        r = await client.post(
            url + "/history/" + key,
            headers=h,
            json={"approve": True, "reason": "Verified source totals"},
        )
        assert r.status_code == status, r.text
    c = await db_session.scalar(
        select(Contribution).where(Contribution.bank_reference == "HISTORY-01")
    )
    assert c.receipt_number and c.journal_entry_id and str(c.bank_account_id) == bank
    r = await client.post(
        url + "/history", headers=officer_headers, json=dict(body, reference="CSV-02")
    )
    assert r.status_code == 409
    d = {"category": "rent", "owner": next(iter(state["owners"])), "days": 5}
    for n in (2, 0):
        r = await client.post(url + "/route", headers=admin_headers, json=d)
        assert r.status_code == 200, r.text
        assert r.json()["assigned"] == n + int(n > 0)
    assert await db_session.scalar(select(Review.id))
    health = await client.get(url + "/health", headers=admin_headers)
    assert health.status_code == 200, health.text
    assert health.json()["assurance"]["checks"]["journal_equilibrium"] == "PASS"
    assert (await client.get(url + "/health", headers=officer_headers)).status_code == 403


@pytest.mark.asyncio
async def test_account_approval(db_session, client, admin_headers, treasurer_headers, admin_user):
    from app.services.controls import Rules, record

    await record(
        db_session,
        "policy",
        admin_user.id,
        {"rules": Rules(review_access=True).model_dump(mode="json")},
    )
    await db_session.commit()
    data = {
        "username": "newstaff",
        "email": "new@example.org",
        "role": "OFFICER",
        "full_name": "New staff",
        "password": "Test-Wanza!12345678",
    }
    url = "/api/v1/users"
    r = await client.post(url, headers=admin_headers, json=data)
    assert r.status_code == 409, r.text
    state = (await client.get("/api/v1/onboarding", headers=treasurer_headers)).json()
    assert data["password"] not in str(state)
    decision = "/api/v1/onboarding/access/" + state["requests"][0]["id"]
    r = await client.post(
        decision, headers=treasurer_headers, json={"approve": True, "reason": "Interview passed"}
    )
    assert r.status_code == 200, r.text
    r = await client.post(url, headers=admin_headers, json=dict(data, role="ADMIN"))
    assert r.status_code == 409
    r = await client.post(url, headers=admin_headers, json=data)
    assert r.status_code == 201, r.text


@pytest.mark.asyncio
async def test_member_inquiries(
    db_session, client, member_user, member_headers, officer_headers, admin_user
):
    from app.models import Member
    from app.services.controls import today

    m = Member(
        member_number="CASE01",
        phone="0900000000",
        full_name="Demo applicant",
        date_joined=today(),
        created_by=admin_user.id,
    )
    db_session.add(m)
    await db_session.flush()
    member_user.member_id = m.id
    await db_session.commit()
    url = "/api/v1/onboarding/inquiry"
    r = await client.post(
        url,
        headers=member_headers,
        json={"kind": "Statement request", "message": "Please check receipt 14"},
    )
    assert r.status_code == 200, r.text
    r = await client.get(url, headers=member_headers)
    assert r.status_code == 200, r.text
    key = r.json()["items"][0]["id"]
    r = await client.post(
        url + "/" + key, headers=officer_headers, json={"reason": "Receipt reviewed"}
    )
    assert r.status_code == 200
    assert (await client.get(url, headers=member_headers)).json()["items"][0][
        "reply"
    ] == "Receipt reviewed"


@pytest.mark.asyncio
async def test_journal_cutover(
    client, db_session, seeded_accounts, officer_headers, treasurer_headers
):
    from sqlalchemy import select

    from app.models import BankAccount, JournalEntry
    from app.services.controls import today

    bank = BankAccount(bank_name="Bank", account_number="12345", account_holder="Test", branch="HQ")
    db_session.add(bank)
    await db_session.flush()
    path = "/api/v1/onboarding/history"
    csv = f"""reference,date,description,account,debit,credit
R1,{today()},Legacy rent,1010,40.05,0
R1,{today()},Legacy rent,4020,0,40.05
R2,{today()},Legacy bill,5010,20,0
R2,{today()},Legacy bill,1010,0,20"""
    body = {
        "reference": "GL-01",
        "bank": str(bank.id),
        "control_total": "60.05",
        "content": csv,
        "mode": "journal",
    }

    async def send(**changes):
        return await client.post(path, headers=officer_headers, json={**body, **changes})

    assert (await send(control_total="60")).status_code == 409
    assert (await send(content=csv.replace("4020", "2010"))).status_code == 422
    assert (await send(content=csv.replace("0,40.05", "0,40.00"))).status_code == 409
    assert (await send()).status_code == 200
    assert (await send(preview=False)).status_code == 200
    assert not await db_session.scalar(select(JournalEntry.id))
    data = (await client.get("/api/v1/onboarding", headers=treasurer_headers)).json()
    res = await client.post(
        path + "/" + data["batches"][0]["id"],
        headers=treasurer_headers,
        json={"approve": True, "reason": "Signed opening book"},
    )
    assert res.status_code == 200 and res.json()["posted"] == 2, res.text
    assert (await send(reference="GL-02")).status_code == 409


@pytest.mark.asyncio
async def test_restrict_and_restore(
    client, admin_headers, treasurer_headers, cashier_headers, auditor_headers, cashier_user
):
    base = "/api/v1/onboarding"

    async def change(role, action, code):
        view = (await client.get(base, headers=auditor_headers)).json()
        permission = next(x for x in view["permissions"] if x["target"] == str(cashier_user.id))
        previous = (permission["restriction"] or {}).get("id")
        res = await client.post(
            base + "/permission",
            headers=role,
            json={
                "target": str(cashier_user.id),
                "capability": "cash.record",
                "reason": "Ticket 110",
                "action": action,
                "previous": previous,
            },
        )
        assert res.status_code == code, res.text

    async def cash(status):
        r = await client.post(
            "/api/v1/enterprise/drawer",
            headers=cashier_headers,
            json={"kind": "Float", "reference": "OP", "amount": "20"},
        )
        assert r.status_code == status, r.text

    await change(treasurer_headers, "restrict", 403)
    await change(admin_headers, "restrict", 200)
    await cash(403)
    await change(admin_headers, "request", 200)
    await cash(403)
    await change(admin_headers, "restore", 409)
    await change(auditor_headers, "restore", 403)
    await change(treasurer_headers, "restore", 200)
    await cash(200)


@pytest.mark.asyncio
async def test_daily_delivery(db_session, monkeypatch):
    from sqlalchemy import select

    from app.models import Control
    from app.services import alerts
    from app.services.controls import record, today

    calls = []

    def sender(url, body, key):
        calls.append((body, key))
        return len(calls) > 1

    with pytest.raises(ValueError):
        alerts.send("http://invalid.example", {}, "test")
    monkeypatch.setattr(alerts, "send", sender)
    monkeypatch.delenv("ERP_ALERT_URL", raising=False)
    report = {
        "day": str(today()),
        "checks": {"balance": "FAIL", "other": "PASS"},
        "issues": {"variance": 2, "identity": 0},
        "private": "excluded",
    }
    await record(db_session, "assurance", None, report, "assurance/test")
    await alerts.deliver(db_session)
    assert not calls
    monkeypatch.setenv("ERP_ALERT_URL", "https://alerts.invalid")
    for _ in range(3):
        await alerts.deliver(db_session)
    assert len(calls) == 2 and calls[0] == calls[1]
    assert calls[0][0] == {
        "day": str(today()),
        "failed_checks": ["balance"],
        "issue_counts": {"variance": 2},
        "status": "attention",
    }
    for kind in ["alert_sent", "alert_failed"]:
        assert await db_session.scalar(select(Control.id).where(Control.kind == kind))


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["Bill", "Invoice"])
async def test_historical_trade(
    kind, client, db_session, seeded_accounts, officer_headers, treasurer_headers
):
    from app.services.controls import today
    from app.services.trade import accepted, register

    path = "/api/v1/onboarding/history"
    csv = f"""reference,date,due,description,amount,budget
TT-01,{today()},{today()},Unpaid delivery,55.50,
TT-02,{today()},{today()},Another delivery,10.00,"""
    batch = {"mode": kind, "reference": "Batch-01", "control_total": "65.50", "content": csv}

    async def stage(**changes):
        return await client.post(path, headers=officer_headers, json={**batch, **changes})

    extended = "\n".join(row + (",party" if i == 0 else ",Partner 01") for i,row in enumerate(csv.splitlines()))
    assert (await stage(content=extended)).status_code == 200
    assert (await stage(content=csv.replace("TT-02", "TT-01"))).status_code == 409
    assert (await stage(control_total="66")).status_code == 409
    assert (await stage()).status_code == 200
    assert (await stage(preview=False)).status_code == 200
    assert not await register(db_session)
    state = (await client.get("/api/v1/onboarding", headers=treasurer_headers)).json()
    item = state["batches"][0]["id"]
    r = await client.post(
        path + "/" + item,
        headers=treasurer_headers,
        json={"approve": True, "reason": "Checked the invoices"},
    )
    assert r.status_code == 200 and r.json()["posted"] == 2, r.text
    trade = accepted(await register(db_session))
    assert len(trade) == 2 and all(x["kind"] == kind and x["review"]["entry"] for x in trade)
    assert (await stage(reference="Batch-02")).status_code == 409


@pytest.mark.asyncio
async def test_findings(client,auditor_headers,officer_headers,treasurer_headers,officer_user):
    from app.services.controls import today
    root="/api/v1/field/findings"
    body={"owner":str(officer_user.id),"severity":"High","due":str(today()),"subject":"Missing proof","evidence":"Invoice A1"}
    assert (await client.post(root,headers=officer_headers,json=body)).status_code==403
    key=(await client.post(root,headers=auditor_headers,json=body)).json()["id"]
    assert not (await client.get(root,headers=treasurer_headers)).json()["items"]
    for actor,action,code in [(officer_headers,"Verify",403),(officer_headers,"Respond",200),
                             (auditor_headers,"Return",200),(officer_headers,"Respond",200),
                             (auditor_headers,"Verify",200),(officer_headers,"Respond",403)]:
        item=(await client.get(root,headers=actor)).json()["items"][0]
        r=await client.post(root+"/"+key,headers=actor,json={"action":action,"text":"Ticket 012","previous":item["previous"]})
        assert r.status_code==code,r.text
    assert item["status"]=="Verified" and len(item["steps"])==4

def test_forecast_tracking_and_supplier_signals():
    from datetime import timedelta
    from decimal import Decimal
    from types import SimpleNamespace

    from app.services.outlook import supplier_signals
    from app.services.planning import horizons, recorded_errors

    history = {"2025-11":"10","2025-12":"20","2026-01":"30"}
    assert horizons(history,["2025-12"])==[]
    assert [v["months"] for v in horizons(history)] == [1,3,6,12]
    saved=[SimpleNamespace(through=date(2025,11,d), payload={"model":"v1","forecasts":[{"months":3,"change":v}]}) for d,v in [(4,"62"),(2,"55")]]
    assert recorded_errors(saved,history,[]) == [["2025-11-02","v1","3","55.00","60.00","5.00"]]
    assert not recorded_errors(saved,history,["2026-01"])
    expenses=[SimpleNamespace(id=i,expense_date=date(2025,1,1)+timedelta(days=i),vendor=" ABC ",amount=Decimal(n),voucher_number=f"V{i}") for i,n in enumerate([20]*6+[90,95])]
    alerts=list(supplier_signals(expenses,Decimal(100)))
    assert any("V6, V7" in a for a in alerts)
    assert any("median" in a for a in alerts)
