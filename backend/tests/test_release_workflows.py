from datetime import date

import pytest

from app.core.exceptions import BusinessValidationError
from app.core.security import hash_password, verify_password


def test_password_limit():
    with pytest.raises(BusinessValidationError):
        hash_password("ሀ" * 25)
    assert not verify_password("x" * 73, hash_password("x" * 72))


async def test_sign_out(client, admin_headers):
    assert (await client.post("/api/v1/auth/logout", headers=admin_headers)).status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=admin_headers)).status_code == 401


async def test_checklist(client, admin_user, admin_headers, member_headers):
    url = "/api/v1/reviews?period=2026-12"
    assert (await client.get(url, headers=member_headers)).status_code == 403
    result = await client.get(url, headers=admin_headers)
    assert len(result.json()["items"]) == 5
    data = dict(key="close/2026-12/bank", due=date.today().isoformat(), version=0,
                owner=str(admin_user.id), complete=True)
    assert (await client.put(url, headers=admin_headers, json=data)).status_code == 422
    data["evidence"] = "Statement 2026-12"
    assert (await client.put(url, headers=admin_headers, json=data)).status_code == 200
    assert (await client.put(url, headers=admin_headers, json=data)).status_code == 409
    refreshed = await client.get(url, headers=admin_headers)
    assert refreshed.json()["items"][0]["completed_by"] == str(admin_user.id)


async def test_bank_preview(client, admin_headers):
    raw = b"date,reference,amount\n2026-01-01,A,30.00\ninvalid,A,NaN\n"
    result = await client.post("/api/v1/bank/batches/preview", headers=admin_headers,
                               files={"file": ("sample.csv", raw, "text/csv")})
    assert result.status_code == 200
    assert not result.json()[0]["errors"]
    assert len(result.json()[1]["errors"]) == 3


async def test_bank_and_vault_role_boundaries(client, member_headers):
    for path in ["bank/accounts", "bank/batches/11111111-1111-1111-1111-111111111111", "vault/register"]:
        assert (await client.get("/api/v1/" + path, headers=member_headers)).status_code == 403
    response = await client.post("/api/v1/vault/upload", headers=member_headers,
        data={"entity_type": "BOARD_RESOLUTION", "entity_id": "11111111-1111-1111-1111-111111111111"},
        files={"file": ("minutes.txt", b"fixture", "text/plain")})
    assert response.status_code == 403


async def test_unpublished_meeting_and_vote_limits(client, admin_headers, member_headers):
    path = "/api/v1/governance"
    response = await client.post(path + "/meetings", headers=admin_headers, json={
        "meeting_number": "BOARD-22", "meeting_type": "REGULAR_BOARD", "meeting_date": "2026-11-01",
        "total_eligible_members": 6, "members_present_count": 5, "agenda": "Budget review",
        "meeting_minutes": "Initial draft", "presided_by": "Test Chair",
    })
    assert response.status_code == 201
    url = path + "/meetings/" + response.json()["id"]
    assert (await client.get(url, headers=member_headers)).status_code == 403
    assert (await client.get(path + "/meetings", headers=member_headers)).json() == []
    result = await client.post(path + "/resolutions", headers=admin_headers, json={
        "meeting_id": response.json()["id"], "resolution_number": "REQ-22", "title": "Test vote",
        "category": "BUDGET_APPROVAL", "resolution_text": "Approve budget",
        "effective_date": "2026-11-02", "votes_in_favor": 4, "votes_against": 2,
    })
    assert result.status_code == 422
    assert (await client.post(url + "/approve", headers=admin_headers)).status_code == 200
    assert (await client.post(url + "/publish", headers=admin_headers)).status_code == 200
    assert (await client.get(url, headers=member_headers)).status_code == 200


async def test_funds_never_fabricate_balances(client, db_session, admin_headers):
    import uuid
    from decimal import Decimal
    from app.models.fund import Fund

    source = Fund(id=uuid.uuid4(), name="Fixture operations", description="Test operations", fund_type="OPERATING",
                  current_balance=Decimal("200.00"), is_active=True)
    dest = Fund(id=uuid.uuid4(), name="Fixture reserve", description="Test reserve", fund_type="RESERVE",
                current_balance=Decimal("50.00"), is_active=True)
    db_session.add_all([source, dest])
    await db_session.commit()
    missing = uuid.uuid4()
    transfer = dict(source_fund_id=str(source.id), destination_fund_id=str(dest.id),
                    amount="201.00", description="Fixture transfer")
    for extra in [{}, {"source_fund_id": str(missing)}, {"destination_fund_id": str(missing)}]:
        result = await client.post("/api/v1/funds/transfers", json={**transfer, **extra}, headers=admin_headers)
        assert result.status_code == 422
    rejected = await client.post("/api/v1/expenses", headers=admin_headers, json={
        "category": "ADMINISTRATIVE", "fund_id": str(missing), "amount": "10.00",
        "expense_date": "2026-12-04", "vendor": "Test vendor", "description": "Fixture expense",
    })
    assert rejected.status_code == 422
    assert await db_session.get(Fund, missing) is None
    assert source.current_balance == 200 and dest.current_balance == 50
    result = await client.post("/api/v1/funds/transfers", headers=admin_headers,
                               json={**transfer, "amount": "45.00"})
    assert result.status_code == 201
    assert source.current_balance == 155 and dest.current_balance == 95
