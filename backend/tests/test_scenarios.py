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
