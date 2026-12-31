from decimal import Decimal

import pytest

from app.services.scenarios import compare


def test_paired_scenarios():
    plan = {"cash":"100", "weeks":[{"start":str(i),"inflow":"20","outflow":"10"} for i in range(13)]}
    args = (plan, Decimal("80"), 2, 25, 1, Decimal("10"))
    result = compare(*args)
    assert result == compare(*args)
    assert result["path"][1] == ["1","110.00","-10.00","-120.00"]
    assert result["first"] == "1" and 0 < result["breach"] < 100
    assert result["p05"] == "-9.20"
    assert compare(plan,Decimal("100"),1,0,0,Decimal("10"))["breach"] == 0


@pytest.mark.asyncio
async def test_compare(client,treasurer_headers,member_headers):
    url = "/api/v1/field/compare"
    body = dict(week=13, spend="20.11", buffer=0, overrun=0, delay=0)
    assert (await client.post(url,json=body,headers=member_headers)).status_code == 403
    result = await client.post(url,json=body,headers=treasurer_headers)
    assert result.json()["path"][-1][-1] == "-20.11"
    assert (await client.post(url,json=dict(body,week=14),headers=treasurer_headers)).status_code == 422


def test_earliest_week():
    plan = {"cash":"0", "weeks":[{"start":str(i),"inflow":"20","outflow":"0"} for i in range(13)]}
    assert compare(plan,Decimal("40"),1,50,1,Decimal(0))["earliest"] == 4
    assert compare(plan,Decimal("40"),1,50,1,Decimal(1))["earliest"] is None


def test_service_cycles():
    from datetime import datetime
    from types import SimpleNamespace

    from app.services.outlook import service_cycles

    day = datetime(2026,1,23).date()
    jobs = [SimpleNamespace(category="HVAC",status="COMPLETED",completed_at=datetime(2026,1,d))
            for d in [1,6,11,11,18,25]]
    assert service_cycles(jobs, day) == [dict(category="HVAC", due=str(day), interval=5,
                                               tests=1, mae=2, days=0)]
    jobs.append(SimpleNamespace(category="HVAC",status="REPORTED"))
    assert not service_cycles(jobs,day)
