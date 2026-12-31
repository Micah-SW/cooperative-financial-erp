import pytest


@pytest.mark.asyncio
async def test_reporting(client, admin_headers, officer_headers, treasurer_headers, admin_user, officer_user):
    root = "/api/v1/enterprise"
    branch = await client.post(root, headers=officer_headers, json=dict(
        kind="Branch", reference="HQ", description="Head office", effective="2024-01-01", amount=0))
    key = branch.json()["id"]
    decision = await client.post(root+"/review/"+key, headers=treasurer_headers,
                                 json={"approve":True,"reason":"Verified"})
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
    staff = (await client.get("/api/v1/onboarding/structure", headers=admin_headers)).json()["staff"]
    assert any(s["position"] and s["position"]["manager"] == item["person"] for s in staff)


def test_uncertainty():
    from app.services.planning import horizons

    series = {f"2025-{m:02}": str(m) for m in range(1, 10)}
    first = horizons(series)[0]
    assert first["range"] == ["6.00","10.00"]
    assert first["tests"] == 6
    assert horizons(series, ["2025-01"])[0]["range"] is None
    assert horizons(series, ["2025-08"]) == []


def test_earned_value():
    from datetime import date
    from app.api.v1.field import earned_value

    x = dict(start="2026-01-01", target="2026-01-11", percent="40", budget="100", spent="50", remaining="60")
    assert earned_value(x,date(2026,1,6)) == dict(earned="40.00", planned="50.00", schedule="-10.00",
                                                spi="0.80", cpi="0.80", headroom="-10.00")
    assert earned_value(x,date(2027,1,6))["planned"] == "100.00"
    assert earned_value(x,date(2025,1,6))["spi"] is None
    assert "schedule" not in earned_value(dict(x,target=None),date(2026,1,6))


@pytest.mark.asyncio
async def test_setup(client, admin_headers, officer_headers):
    url = "/api/v1/onboarding"
    body = dict(legal_name="Sample society", legal_form="Cooperative",
                registration="DEMO-001", fiscal_start="2026-01-01")
    initial = (await client.get(url,headers=admin_headers)).json()["guide"]
    assert not initial["profile"] and not initial["checks"][0]["observed"]
    assert (await client.post(url+"/profile", json=body, headers=officer_headers)).status_code == 403
    assert (await client.post(url+"/profile", json=body, headers=admin_headers)).status_code == 200
    assert (await client.post(url+"/profile", json=body, headers=admin_headers)).status_code == 409
    state = (await client.get(url,headers=admin_headers)).json()["guide"]
    assert state["profile"]["legal_name"] == body["legal_name"]
    assert state["checks"][0]["observed"] and not state["checks"][1]["observed"]


def test_network_boundaries():
    from collections import defaultdict
    from app.api.v1.executive import trace_network
    from app.services.trade import Register

    rows = Register({}, defaultdict(list))
    for i in range(5):
        parent = str(i-1) if i else None
        node = dict(id=str(i), parent=parent, review={"approve":i!=4}, kind="Bill", reference=str(i), amount="1")
        rows[str(i)] = node
        rows.tree[parent].append(node)
    graph = trace_network(rows, rows["2"])
    assert [x["id"] for x in graph["nodes"]] == ["2","1","3","0"]
    assert graph["nodes"][-1]["depth"] == 2 and not graph["partial"]
    assert trace_network(rows, rows["2"], limit=2)["partial"]
