import pytest


@pytest.mark.asyncio
async def test_personal_accounts_use_portal(client, member_headers):
    member_id = "00000000-0000-0000-0000-000000000001"
    for path in ("", f"/{member_id}", f"/{member_id}/statement"):
        response = await client.get(f"/api/v1/members{path}", headers=member_headers)
        assert response.status_code == 403
    for path in ("contributions", "expenses", "funds", "approvals/requests", "bank/suspense"):
        response = await client.get(f"/api/v1/{path}", headers=member_headers)
        assert response.status_code == 403
    response = await client.get("/api/v1/portal/me", headers=member_headers)
    assert response.status_code == 404  # account has no explicit member link


@pytest.mark.asyncio
async def test_member_link_and_statement(client, db_session, admin_user, admin_headers):
    from tests.test_members.test_members_api import _open_membership

    await _open_membership(db_session, admin_user)
    member = {
        "member_number": "MEM-LINK-01",
        "full_name": "Portal Test",
        "phone": "+251911333444",
        "date_joined": "2024-03-01",
    }
    created = await client.post("/api/v1/members", json=member, headers=admin_headers)
    assert created.status_code == 201
    credentials = {"username": "portal_test", "password": "Test-only-9845"}
    account = dict(credentials, role="MEMBER", email="test@example.org",
                   full_name="Portal Test", member_number=member["member_number"])
    response = await client.post("/api/v1/users", json=account, headers=admin_headers)
    assert response.status_code == 201
    login = await client.post("/api/v1/auth/login", json=credentials)
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    profile = await client.get("/api/v1/portal/me", headers=headers)
    assert profile.json()["member_id"] == created.json()["id"]
    statement = await client.get("/api/v1/portal/statement", headers=headers)
    assert statement.json()["member"]["id"] == created.json()["id"]
    assert statement.json()["net_balance"] == "0.00"
    assert statement.json()["is_reconciled_to_gl"] is None


@pytest.mark.asyncio
async def test_link_existing_account_and_filter_activity(
    client, db_session, admin_user, admin_headers, member_user, member_headers
):
    import uuid
    from datetime import date
    from decimal import Decimal

    from app.models.contribution import Contribution
    from tests.test_members.test_members_api import _open_membership

    await _open_membership(db_session, admin_user)
    member = {
        "member_number": "MEM-LINK-02",
        "full_name": "Existing Member",
        "phone": "+251911333445",
        "date_joined": "2024-03-01",
        "email": member_user.email,
    }
    created = await client.post("/api/v1/members", json=member, headers=admin_headers)
    assert created.status_code == 201
    assert (await client.get("/api/v1/portal/me", headers=member_headers)).status_code == 404
    path = f"/api/v1/users/{member_user.id}"
    payload = {"member_number": member["member_number"]}
    linked = await client.patch(path, json=payload, headers=admin_headers)
    assert linked.json()["member_id"] == created.json()["id"]
    # Binding a personal account revokes sessions issued before the link.
    assert (await client.get("/api/v1/portal/me", headers=member_headers)).status_code == 401
    from app.core.security import create_access_token
    token = create_access_token({"sub": str(member_user.id), "username": member_user.username, "role": member_user.role})
    member_headers = {"Authorization": f"Bearer {token}"}
    assert (await client.patch(path, json=payload, headers=admin_headers)).status_code == 422
    for day in [1, 2, 3]:
        db_session.add(Contribution(
            member_id=uuid.UUID(created.json()["id"]), contribution_date=date(2025, 1, day),
            member_amount=Decimal("300.00"), operating_amount=Decimal("50.00"),
            total_amount=Decimal("350.00"), status="RECORDED", bank_reference=f"REF-{day}",
            created_by=admin_user.id,
        ))
    await db_session.commit()
    result = await client.get(
        "/api/v1/portal/statement?from_date=2025-01-02&to_date=2025-01-02",
        headers=member_headers,
    )
    assert result.status_code == 200
    assert [row["bank_reference"] for row in result.json()["contributions"]] == ["REF-2"]
    assert result.json()["net_balance"] == "0.00"
    report_url = "/api/v1/reports/member-compliance"
    initial = (await client.get(report_url, headers=admin_headers)).json()
    assert initial["items"][0]["cycles_due"] == 0
    assert initial["items"][0]["total_arrears"] is None
    year = date.today().year - 1
    response = await client.post(
        "/api/v1/schedules/generate", json={"fiscal_year": year}, headers=admin_headers
    )
    assert response.status_code == 201
    report = (await client.get(report_url, headers=admin_headers)).json()
    assert report["items"][0]["total_paid"] == "0.00"
    assert report["items"][0]["arrears_count"] == 12
    assert report["items"][0]["total_arrears"] == "4200.00"
