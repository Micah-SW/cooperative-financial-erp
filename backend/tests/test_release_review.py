import pytest

from app.api.v1.onboarding import GATES


@pytest.mark.asyncio
async def test_release_review(client, admin_headers, auditor_headers, member_headers):
    url = "/api/v1/onboarding/release/v1.0"
    async def status():
        res = await client.get(url, headers=auditor_headers)
        return res.json()["gates"]

    async def act(gate, action, headers, code=200, stale=False):
        history = (await status())[gate]
        prior = history[0]["id"] if history and not stale else ""
        res = await client.post(url, headers=headers, json=dict(gate=gate, action=action,
                                reference="Record 432", previous=prior))
        assert res.status_code == code, res.text

    assert (await client.get(url, headers=member_headers)).status_code == 403
    await act(GATES[-1],"Submit", admin_headers,409)
    await act(GATES[0],"Submit", auditor_headers,403)
    await act(GATES[0],"Submit", admin_headers)
    await act(GATES[0],"Accept", admin_headers,403)
    await act(GATES[0],"Accept", auditor_headers,409,True)
    await act(GATES[0],"Return", auditor_headers)
    for gate in GATES:
        await act(gate,"Submit",admin_headers)
        await act(gate,"Accept",auditor_headers)
    assert not any((await client.get(url+"b",headers=admin_headers)).json()["gates"].values())
    await act(GATES[0],"Withdraw",admin_headers)
    assert (await status())[GATES[-1]][0]["action"] == "Withdraw"
