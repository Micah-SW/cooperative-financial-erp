import os
from tempfile import TemporaryDirectory

import pytest


@pytest.mark.asyncio
async def test_reporting(
    client, admin_headers, officer_headers, treasurer_headers, admin_user, officer_user
):
    root = "/api/v1/enterprise"
    branch = await client.post(
        root,
        headers=officer_headers,
        json=dict(
            kind="Branch",
            reference="HQ",
            description="Head office",
            effective="2024-01-01",
            amount=0,
        ),
    )
    key = branch.json()["id"]
    decision = await client.post(
        root + "/review/" + key,
        headers=treasurer_headers,
        json={"approve": True, "reason": "Verified"},
    )
    assert decision.status_code == 200, decision.text
    url = "/api/v1/onboarding/position"
    item = dict(unit=key, person=str(admin_user.id), title="Director")
    assert (await client.post(url, headers=officer_headers, json=item)).status_code == 403
    version = (await client.post(url, headers=admin_headers, json=item)).json()["id"]
    assert (await client.post(url, headers=admin_headers, json=item)).status_code == 409
    child = dict(item, person=str(officer_user.id), manager=item["person"], title="Officer")
    assert (await client.post(url, headers=admin_headers, json=child)).status_code == 200
    loop = dict(item, manager=child["person"], previous=version)
    assert (await client.post(url, headers=admin_headers, json=loop)).status_code == 409
    staff = (await client.get("/api/v1/onboarding/structure", headers=admin_headers)).json()[
        "staff"
    ]
    assert any(s["position"] and s["position"]["manager"] == item["person"] for s in staff)


@pytest.mark.asyncio
async def test_offline_branch(
    client, admin_headers, officer_headers, treasurer_headers, admin_user, officer_user,
    treasurer_user, member_headers,
):
    root = "/api/v1/enterprise"
    stages = "/api/v1/field/stages"
    endpoint = stages + "/branch"
    assert (await client.get(endpoint, headers=officer_headers)).status_code == 403
    branch = (await client.post(root, headers=officer_headers, json=dict(
        kind="Branch", reference="B1", description="North office", effective="2024-01-01",
        amount=0,
    ))).json()["id"]
    assert (await client.post(root + "/review/" + branch, headers=treasurer_headers,
                              json={"approve": True, "reason": "Verified"})).status_code == 200
    assert (await client.post("/api/v1/onboarding/position", headers=admin_headers, json=dict(
        unit=branch, person=str(officer_user.id), title="Clerk",
    ))).status_code == 200
    reviewers = [dict(owner=str(u.id), title="Check records", days=2)
                 for u in (admin_user, treasurer_user)]
    template = (await client.post(stages + "/template", headers=admin_headers, json=dict(
        title="Site inspection", stages=reviewers,
    ))).json()["id"]
    config = (await client.get(endpoint, headers=officer_headers)).json()
    assert config.pop("templates")[template] == "Site inspection"
    if binary := os.getenv("ERP_GATEWAY_TEST_BINARY"):
        with TemporaryDirectory(prefix="erp-branch-") as tmp_path:
            await exercise_gateway(binary, tmp_path, officer_headers, template)
    data = dict(**config, event="a"*32, template=template, subject="Inspect pump")
    for actor in (member_headers, admin_headers):
        assert (await client.post(endpoint, json=data, headers=actor)).status_code == 403
    for field in ("branch", "officer"):
        assert (await client.post(endpoint, headers=officer_headers,
                                  json={**data, field: str(admin_user.id)})).status_code == 403
    async def send(**changes):
        return await client.post(endpoint, json={**data, **changes}, headers=officer_headers)
    assert (await send(amount=10)).status_code == 422
    result = await send()
    assert result.status_code == 200, result.text
    assert (await send(subject="Different request")).status_code == 409
    await client.post(stages + "/retire/" + template, headers=admin_headers)
    assert (await send()).json() == result.json()
    assert (await send(event="b"*32)).status_code == 409
    cases = (await client.get(stages, headers=admin_headers)).json()["items"]
    assert [c["subject"] for c in cases] == ["[North office] Inspect pump"] + (
        ["[North office] Verify roof"] if binary else []
    )


async def exercise_gateway(binary, tmp_path, headers, template):
    """Exercise the Go client against the test session without production services."""
    import asyncio
    import json
    import secrets
    import socket
    import subprocess

    import uvicorn
    from app.main import app

    key = secrets.token_hex(32)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="error"))
        task = asyncio.create_task(server.serve(sockets=[sock]))

        async def call(action):
            env = dict(os.environ, ERP_QUEUE_KEY=key, ERP_BRANCH_TOKEN="")
            if action in ("init", "sync"):
                env["ERP_BRANCH_TOKEN"] = headers["Authorization"].split()[1]
            result = await asyncio.to_thread(
                subprocess.run,
                [binary, "gateway", "-action", action, "-dir", str(tmp_path),
                 "-url", origin, "-template", template],
                env=env, input="Verify roof", text=True, capture_output=True, timeout=20,
            )
            assert result.returncode == 0, result.stderr
            return json.loads(result.stdout)

        try:
            async with asyncio.timeout(10):
                while not server.started:
                    await asyncio.sleep(0.05)
            await call("init")
            event = (await call("add"))["queued"]
            assert (await call("status"))["pending"] == [event]
            assert (await call("sync"))["Event"] == event
            assert not (await call("status"))["pending"]
        finally:
            server.should_exit = True
            await task


def test_uncertainty():
    from app.services.planning import horizons

    series = {f"2025-{m:02}": str(m) for m in range(1, 10)}
    first = horizons(series)[0]
    assert first["range"] == ["6.00", "10.00"]
    assert first["tests"] == 6
    assert horizons(series, ["2025-01"])[0]["range"] is None
    assert horizons(series, ["2025-08"]) == []


def test_earned_value():
    from datetime import date
    from app.api.v1.field import earned_value

    x = dict(
        start="2026-01-01",
        target="2026-01-11",
        percent="40",
        budget="100",
        spent="50",
        remaining="60",
    )
    assert earned_value(x, date(2026, 1, 6)) == dict(
        earned="40.00",
        planned="50.00",
        schedule="-10.00",
        spi="0.80",
        cpi="0.80",
        headroom="-10.00",
    )
    assert earned_value(x, date(2027, 1, 6))["planned"] == "100.00"
    assert earned_value(x, date(2025, 1, 6))["spi"] is None
    assert "schedule" not in earned_value(dict(x, target=None), date(2026, 1, 6))


@pytest.mark.asyncio
async def test_setup(client, admin_headers, officer_headers):
    url = "/api/v1/onboarding"
    body = dict(
        legal_name="Sample society",
        legal_form="Cooperative",
        registration="DEMO-001",
        fiscal_start="2026-01-01",
    )
    initial = (await client.get(url, headers=admin_headers)).json()["guide"]
    assert not initial["profile"] and not initial["checks"][0]["observed"]
    assert (
        await client.post(url + "/profile", json=body, headers=officer_headers)
    ).status_code == 403
    assert (
        await client.post(url + "/profile", json=body, headers=admin_headers)
    ).status_code == 200
    assert (
        await client.post(url + "/profile", json=body, headers=admin_headers)
    ).status_code == 409
    state = (await client.get(url, headers=admin_headers)).json()["guide"]
    assert state["profile"]["legal_name"] == body["legal_name"]
    assert state["checks"][0]["observed"] and not state["checks"][1]["observed"]


def test_network_boundaries():
    from collections import defaultdict
    from app.api.v1.executive import trace_network
    from app.services.trade import Register

    rows = Register({}, defaultdict(list))
    for i in range(5):
        parent = str(i - 1) if i else None
        node = dict(
            id=str(i),
            parent=parent,
            review={"approve": i != 4},
            kind="Bill",
            reference=str(i),
            amount="1",
        )
        rows[str(i)] = node
        rows.tree[parent].append(node)
    graph = trace_network(rows, rows["2"])
    assert [x["id"] for x in graph["nodes"]] == ["2", "1", "3", "0"]
    assert graph["nodes"][-1]["depth"] == 2 and not graph["partial"]
    assert trace_network(rows, rows["2"], limit=2)["partial"]


@pytest.mark.asyncio
async def test_budget_revisions(client, officer_headers, treasurer_headers):
    from app.services.controls import today
    from datetime import timedelta

    root = "/api/v1/enterprise"

    async def propose(kind, ref, amount, code=200, **extra):
        body = dict(
            kind=kind,
            reference=ref,
            amount=amount,
            description="Updated plan",
            effective=str(today()),
            **extra,
        )
        res = await client.post(root, headers=officer_headers, json=body)
        assert res.status_code == code, res.text
        return res.json().get("id")

    async def approve(key, code=200):
        res = await client.post(
            root + "/review/" + key,
            headers=treasurer_headers,
            json=dict(approve=True, reason="Checked"),
        )
        assert res.status_code == code, res.text

    budget = await propose("Budget", "BG", 100, due=str(today() + timedelta(days=60)))
    await approve(budget)
    await approve(await propose("Commitment", "CO", 60, parent=budget))
    await propose("Revision", "RA", 59, 409, parent=budget, version=budget)
    a = await propose("Revision", "RB", 70, parent=budget, version=budget)
    b = await propose("Revision", "RC", 120, parent=budget, version=budget)
    await approve(a)
    await approve(b, 409)
    await propose("Commitment", "CC", 11, 409, parent=budget)
    await approve(await propose("Revision", "RD", 110, parent=budget, version=a))
    await approve(await propose("Commitment", "CE", 50, parent=budget))
    items = (await client.get(root, headers=officer_headers)).json()["rows"]
    item = next(r for r in items if r["id"] == budget)
    assert item["cap"] == "110" and item["amount"] == "100" and item["remaining"] == "0"


def test_remittance_identity():
    from types import SimpleNamespace as Row
    from app.services.remittance import MemberIndex

    people = [
        Row(id=1, member_number="MEM-0001", full_name="አበበ ከበደ", phone="0912345678"),
        Row(id=2, member_number="MEM-0002", full_name="Abebe Kebede", phone="+251912345678"),
    ]

    def deposit(text, day=5, bank=1, person=1):
        return Row(
            narrative=text,
            bank_account_id=bank,
            amount=350,
            statement_date=day,
            reconciled_to_id=person,
        )

    phrase = "Sender deposit ABC123"
    index = MemberIndex(people, [deposit(phrase, day) for day in (1, 2, 3)])
    assert index.suggest(deposit("አበበ፡ከበደ"))[0].id == 1
    assert index.suggest(deposit("Abebe Kebede"))[0].id == 2
    assert index.suggest(deposit("MEM-0001 and MEM-0002"))[0] is None
    assert index.suggest(deposit("MEM-00012"))[0] is None
    assert index.suggest(deposit("+251 912 345 678"))[0] is None
    assert index.suggest(deposit("MEM-0001 Abebe Kebede"))[0] is None
    assert index.suggest(deposit(phrase))[0].id == 1
    assert index.suggest(deposit(phrase, bank=2))[0] is None
    assert index.suggest(deposit(phrase, day=3))[0] is None
    assert index.suggest(deposit("Abebex Kebede"))[0] is None


@pytest.mark.asyncio
async def test_duplicate_privacy(client, db_session, admin_user, auditor_headers, officer_headers):
    from app.models import Member
    from app.services.controls import today

    for i, phone in enumerate(("0912345678", "+251912345678")):
        db_session.add(
            Member(
                member_number=f"QA-00{i}",
                full_name="Sample",
                phone=phone,
                email=("Demo" if i else "demo") + "@example.org",
                date_joined=today(),
                created_by=admin_user.id,
            )
        )
    await db_session.commit()
    path = "/api/v1/onboarding/duplicates"
    assert (await client.get(path, headers=officer_headers)).status_code == 403
    res = await client.get(path, headers=auditor_headers)
    assert {x["reason"] for x in res.json()["groups"]} == {"Email", "Phone"}
    assert "912345678" not in res.text and "@example.org" not in res.text
    report = await client.get("/api/v1/onboarding/health", headers=auditor_headers)
    assert report.json()["assurance"]["issues"]["potential_duplicate_groups"] == 2


@pytest.mark.asyncio
async def test_appointment(
    client, db_session, member_user, admin_user, officer_headers, member_headers
):
    from app.models import Member
    from app.services.controls import today
    from datetime import timedelta

    m = Member(
        member_number="VIS01",
        phone="0900000000",
        full_name="Demo visitor",
        date_joined=today(),
        created_by=admin_user.id,
    )
    db_session.add(m)
    await db_session.flush()
    member_user.member_id = m.id
    await db_session.commit()
    root = "/api/v1/onboarding/appointments"
    offer = dict(day=str(today() + timedelta(days=1)), time="09:30", location="Reception")
    assert (await client.post(root, headers=member_headers, json=offer)).status_code == 403
    for code in [200, 409]:
        response = await client.post(root, headers=officer_headers, json=offer)
        assert response.status_code == code, response.text
    slot = (await client.get(root, headers=member_headers)).json()["slots"][0]
    assert "owner" not in slot and "member" not in slot
    url = root + "/" + slot["id"]
    for code in [200, 409]:
        res = await client.post(
            url, headers=member_headers, json=dict(previous=slot["previous"], action="Book")
        )
        assert res.status_code == code, res.text
    latest = (await client.get(root, headers=officer_headers)).json()["slots"][0]
    assert latest["member"] == str(m.id)
    res = await client.post(
        url, headers=officer_headers, json=dict(previous=latest["previous"], action="Complete")
    )
    assert res.status_code == 409
    res = await client.post(
        url, headers=member_headers, json=dict(previous=latest["previous"], action="Cancel")
    )
    assert res.json()["status"] == "Cancelled"


def test_explain_variance():
    from app.api.v1.field import explain_variance

    def book(rows):
        return dict(balanced=True, statements={"Income statement": rows})

    a = book([["40", "Rent", "REVENUE", "1,000.00"], ["50", "Power", "EXPENSE", "100.01"]])
    b = book([["40", "Rent", "REVENUE", "1,010.00"], ["51", "Water", "EXPENSE", "90.00"]])
    report = explain_variance("surplus", a, b, 2025 * 12 + 11, 2026 * 12)
    assert report["lines"][1][1] == "Power"
    assert report["lines"][-1][2:] == ["899.99", "920.00", "20.01"]
    assert report["from"] == "2025-12"


@pytest.mark.asyncio
async def test_decision_comparison(client, officer_headers, treasurer_headers):
    from app.services.controls import today

    root = "/api/v1/enterprise"
    body = dict(
        kind="Decision",
        reference="RC1",
        description="Repair roof",
        expected="-125.75",
        effective=str(today()),
        due=str(today()),
    )
    assert (await client.post(root, headers=officer_headers, json=body)).status_code == 409
    body.update(
        alternative="Replace roof", alternative_impact="-300.50", rationale="Within useful life"
    )
    proposal = await client.post(root, headers=officer_headers, json=body)
    key = proposal.json()["id"]
    res = await client.post(
        root + "/review/" + key,
        headers=treasurer_headers,
        json=dict(approve=True, reason="Checked"),
    )
    assert res.status_code == 200, res.text
    path = "/api/v1/onboarding/result/" + key
    for code in [200, 409]:
        result = await client.post(
            path, headers=treasurer_headers, json=dict(actual="-150.00", result="Repaired")
        )
        assert result.status_code == code, result.text
    result = (await client.get("/api/v1/onboarding/structure", headers=officer_headers)).json()
    comparison = result["decisions"][0]["comparison"]
    assert comparison["variance"] == "-24.25" and comparison["advantage"] == "174.75"


@pytest.mark.asyncio
async def test_worker_continues_after_error():
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock

    from app.services.board import run_jobs

    sessions = []

    @asynccontextmanager
    async def factory():
        session = AsyncMock()
        sessions.append(session)
        yield session

    result = await run_jobs(
        factory,
        [
            ("First", AsyncMock(side_effect=RuntimeError("private detail"))),
            ("Second", AsyncMock(return_value="Retry pending")),
            ("Third", AsyncMock(return_value=None)),
        ],
    )
    assert [j["state"] for j in result] == ["Failed", "Retry pending", "Completed"]
    assert "private detail" not in str(result)
    sessions[0].commit.assert_not_awaited()
    sessions[1].commit.assert_awaited_once()
    sessions[2].commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_camt(db_session, admin_user, admin_headers, client):
    from app.models import BankAccount
    from app.services.camt import credit_csv
    from app.core.exceptions import ValidationError

    bank = BankAccount(
        bank_name="Sample", account_number="009090", branch="North", account_holder="Sample"
    )
    db_session.add(bank)
    await db_session.commit()
    content = b"""<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08">
      <BkToCstmrStmt><Stmt><Acct><Id><Othr><Id>009090</Id></Othr></Id><Ccy>ETB</Ccy></Acct>
      <Bal><Tp><CdOrPrtry><Cd>OPBD</Cd></CdOrPrtry></Tp><Amt Ccy="ETB">10.00</Amt><CdtDbtInd>CRDT</CdtDbtInd></Bal>
      <Bal><Tp><CdOrPrtry><Cd>CLBD</Cd></CdOrPrtry></Tp><Amt Ccy="ETB">40.05</Amt><CdtDbtInd>CRDT</CdtDbtInd></Bal>
      <Ntry><AcctSvcrRef>ABC-123</AcctSvcrRef><Amt Ccy="ETB">30.05</Amt><CdtDbtInd>CRDT</CdtDbtInd>
      <Sts><Cd>BOOK</Cd></Sts><BookgDt><Dt>2025-11-25</Dt></BookgDt><AddtlNtryInf>Test</AddtlNtryInf></Ntry>
      </Stmt></BkToCstmrStmt></Document>"""
    for bad in [
        content.replace(b"40.05", b"41.05"),
        content.replace(b"009090", b"999999"),
        content.replace(b"ETB", b"USD"),
        content.replace(b"CRDT", b"DBIT"),
        content.replace(b"BOOK", b"PDNG"),
        b"<!DOCTYPE test>" + content,
    ]:
        with pytest.raises(ValidationError):
            credit_csv(bad, bank.account_number)

    async def send(action):
        return await client.post(
            "/api/v1/bank/batches/" + action,
            headers=admin_headers,
            data={"bank_account_id": str(bank.id)},
            files={"file": ("sample.xml", content, "application/xml")},
        )

    preview = await send("preview")
    assert preview.json()[0]["balance"] == "40.05", preview.text
    result = await send("upload")
    assert result.status_code == 201 and result.json()["file_format"] == "CAMT053", result.text
    assert (await send("upload")).status_code == 422


@pytest.mark.asyncio
async def test_review_stages(
    client,
    admin_headers,
    officer_headers,
    treasurer_headers,
    admin_user,
    treasurer_user,
    auditor_headers,
    member_headers,
):
    url = "/api/v1/field/stages"

    async def post(path, body, actor, code=200):
        response = await client.post(url + "/" + path, headers=actor, json=body)
        assert response.status_code == code, response.text
        return response.json()

    first = dict(owner=str(admin_user.id), title="Check records", days=3)
    second = dict(owner=str(treasurer_user.id), title="Sign off", days=2)
    template = dict(title="Stock review", stages=[first, second])
    await post("template", dict(template, stages=[first, first]), admin_headers, 409)
    await post("template", template, officer_headers, 403)
    key = (await post("template", template, admin_headers))["id"]
    body = dict(template=key, subject="Check inventory records")
    await post("start", body, admin_headers, 409)
    item = (await post("start", body, officer_headers))["id"]
    await post("retire/" + key, {}, admin_headers)
    await post("start", body, officer_headers, 409)
    assert (await client.get(url, headers=member_headers)).status_code == 403
    path = "review/" + item
    review = dict(previous=item, action="Approve", note="Verified inventory")
    for who in (officer_headers, treasurer_headers, auditor_headers):
        await post(path, review, who, 403)
    await post(path, review, admin_headers)
    state = (await client.get(url, headers=treasurer_headers)).json()["items"][0]
    await post(path, review, treasurer_headers, 409)
    await post(path, dict(review, previous=state["previous"]), treasurer_headers)
    state = (await client.get(url, headers=auditor_headers)).json()["items"][0]
    assert len(state["history"]) == 2 and state["status"] == "Approved" and state["actions"] == []
