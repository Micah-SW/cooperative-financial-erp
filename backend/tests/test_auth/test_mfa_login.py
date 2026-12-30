import pytest

from app.services.mfa_service import generate_totp_code


@pytest.mark.asyncio
async def test_login_requires_enrolled_factor(client, admin_headers):
    setup = await client.post("/api/v1/auth/mfa/setup", headers=admin_headers)
    secret = setup.json()["secret"]
    enabled = await client.post(
        "/api/v1/auth/mfa/enable", headers=admin_headers,
        json={"secret": secret, "totp_code": generate_totp_code(secret)},
    )
    assert (await client.get("/api/v1/auth/me", headers=admin_headers)).status_code == 401
    recovery = enabled.json()["recovery_codes"][0]
    login = "/api/v1/auth/login"
    credentials = {"username": "admin_test", "password": "admin_pass123"}
    challenge = await client.post(login, json=credentials)
    assert challenge.status_code == 401
    assert challenge.json()["detail"]["error_code"] == "MFA_REQUIRED"
    assert "access_token" not in challenge.json()
    for code in (generate_totp_code(secret), recovery):
        signed_in = await client.post(login, json=dict(credentials, second_factor=code))
        assert signed_in.json()["access_token"]
        assert signed_in.json()["user"]["is_mfa_enabled"]
    used = await client.post(login, json=dict(credentials, second_factor=recovery))
    assert used.status_code == 401


@pytest.mark.asyncio
async def test_password_change_invalidates_earlier_session(client, admin_headers):
    changed = await client.post(
        "/api/v1/auth/change-password", headers=admin_headers,
        json={"current_password": "admin_pass123", "new_password": "Changed-pass456"},
    )
    assert changed.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=admin_headers)).status_code == 401
