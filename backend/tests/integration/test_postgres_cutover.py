"""Exercise review, capability withdrawal and restored privileges with real DB locks."""

import uuid

import pytest
from sqlalchemy import select, text

from app.core.security import create_access_token, hash_password
from app.models import BankAccount, JournalEntry, User
from app.services.controls import today
from app.services.ledger_service import ledger_service

pytestmark = pytest.mark.postgres


@pytest.mark.asyncio
async def test_postgres_import_hold_and_resume(pg_client, pg_session):
    password = hash_password(uuid.uuid4().hex)
    users = {}
    headers = {}
    for role in ("ADMIN", "OFFICER", "TREASURER"):
        username = "cutover_" + uuid.uuid4().hex[:10]
        actor = User(
            id=uuid.uuid4(),
            username=username,
            email=username + "@coop.local",
            hashed_password=password,
            full_name=username,
            role=role,
            is_active=True,
        )
        pg_session.add(actor)
        await pg_session.flush()
        users[role] = actor
        token = create_access_token(data={"sub": str(actor.id), "username": username, "role": role})
        headers[role] = {"Authorization": "Bearer " + token}
    bank = BankAccount(
        bank_name="Fixture", account_number="087654", account_holder="Test", branch="HQ"
    )
    pg_session.add(bank)
    await pg_session.flush()
    await ledger_service.bootstrap_chart_of_accounts(pg_session, users["ADMIN"].id)
    root = "/api/v1/onboarding"

    async def post(endpoint, role, payload, expected=200):
        response = await pg_client.post(root + endpoint, headers=headers[role], json=payload)
        assert response.status_code == expected, response.text
        return response.json()

    async def state():
        return (await pg_client.get(root, headers=headers["TREASURER"])).json()

    ref = uuid.uuid4().hex.upper()
    await post(
        "/history",
        "OFFICER",
        {
            "mode": "journal",
            "bank": str(bank.id),
            "reference": ref,
            "control_total": "20.25",
            "content": f"""reference,date,description,account,debit,credit
{ref},{today()},Historic expense,5010,20.25,0
{ref},{today()},Historic expense,1010,0,20.25""",
            "preview": False,
        },
    )
    batch = (await state())["batches"][0]["id"]
    permission = {
        "target": str(users["OFFICER"].id),
        "capability": "history.submit",
        "reason": "Cutover reconciliation",
    }
    await post("/permission", "ADMIN", {**permission, "action": "restrict"})
    decision = {"approve": True, "reason": "Verified against source book"}
    await post("/history/" + batch, "TREASURER", decision, 403)
    query = select(JournalEntry.id).where(JournalEntry.idempotency_key == "history/" + ref)
    assert not await pg_session.scalar(query)
    for action, role in (("request", "ADMIN"), ("restore", "TREASURER")):
        cap = next(
            p
            for p in (await state())["permissions"]
            if p["target"] == permission["target"] and p["capability"] == "history.submit"
        )
        await post(
            "/permission",
            role,
            {**permission, "action": action, "previous": cap["restriction"]["id"]},
        )
    assert (await post("/history/" + batch, "TREASURER", decision))["posted"] == 1
    await pg_session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert await pg_session.scalar(query)
    await post("/history/" + batch, "TREASURER", decision, 409)
