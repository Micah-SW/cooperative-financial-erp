"""
Unit and Integration Tests for 2-Person Break-Glass Recovery and Stakeholder MFA.

Compliance: NIST SP 800-92 / OWASP ASVS Level 2
"""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import BreakGlassStatus
from app.core.exceptions import BusinessValidationError
from app.core.security import hash_password, verify_password
from app.models.break_glass import Trustee
from app.models.user import User
from app.services.break_glass_service import break_glass_service
from app.services.mfa_service import generate_totp_code, mfa_service


@pytest.mark.asyncio
async def test_mfa_workflow_and_recovery_codes(db_session: AsyncSession, admin_user: User):
    """
    Verify complete MFA lifecycle:
        1. Setup generates Base32 secret and valid otpauth URI.
        2. Bad code rejected.
        3. Valid code activates MFA and returns 10 recovery codes.
        4. TOTP challenge verification works.
        5. Single-use recovery code redemption works once and cannot be reused.
        6. Disable MFA requires correct password.
    """
    # 1. Setup
    setup_data = await mfa_service.setup_mfa(db_session, user_id=admin_user.id)
    secret = setup_data["secret"]
    assert len(secret) >= 16
    assert "otpauth://totp/" in setup_data["otpauth_uri"]

    # 2. Bad TOTP code rejected
    with pytest.raises(BusinessValidationError):
        await mfa_service.enable_mfa(db_session, user_id=admin_user.id, secret=secret, totp_code="000000")

    # 3. Valid code activates MFA
    valid_code = generate_totp_code(secret)
    enable_res = await mfa_service.enable_mfa(
        db_session,
        user_id=admin_user.id,
        secret=secret,
        totp_code=valid_code,
    )
    await db_session.commit()

    assert enable_res["is_mfa_enabled"] is True
    assert len(enable_res["recovery_codes"]) == 10
    recovery_code_1 = enable_res["recovery_codes"][0]

    # Verify user state
    await db_session.refresh(admin_user)
    assert admin_user.is_mfa_enabled is True
    assert admin_user.totp_secret.startswith("v1:")
    assert secret not in admin_user.totp_secret

    # 4. Challenge verification
    assert await mfa_service.verify_totp(db_session, user_id=admin_user.id, totp_code=generate_totp_code(secret)) is True
    assert await mfa_service.verify_totp(db_session, user_id=admin_user.id, totp_code="123456") is False

    # 5. Recovery code redemption
    redeemed = await mfa_service.redeem_recovery_code(db_session, user_id=admin_user.id, recovery_code=recovery_code_1)
    await db_session.commit()
    assert redeemed is True

    # Redeeming the same recovery code a second time MUST fail
    redeemed_again = await mfa_service.redeem_recovery_code(
        db_session, user_id=admin_user.id, recovery_code=recovery_code_1
    )
    assert redeemed_again is False

    # 6. Disable MFA with password
    # Wrong password fails
    with pytest.raises(BusinessValidationError):
        await mfa_service.disable_mfa(db_session, user_id=admin_user.id, password="WrongPassword!")

    # Correct password succeeds
    disabled = await mfa_service.disable_mfa(db_session, user_id=admin_user.id, password="admin_pass123")
    await db_session.commit()
    assert disabled is True

    await db_session.refresh(admin_user)
    assert admin_user.is_mfa_enabled is False
    assert admin_user.totp_secret is None


@pytest.mark.asyncio
async def test_2_person_break_glass_quorum_workflow(db_session: AsyncSession, admin_user: User):
    """
    Verify 2-person break-glass quorum:
        1. Initiation generates incident in PENDING status.
        2. 1 trustee approval leaves status as PENDING (no token issued).
        3. Same trustee approving twice is rejected (duplicate sign-off prevented).
        4. 2nd distinct trustee approval satisfies 2-of-3 quorum, sets APPROVED, and issues emergency token.
        5. Execution with emergency token rotates user password and sets EXECUTED.
    """
    # Seed 2 active trustees
    passphrase_1 = "ChairpersonSecretPass2026!"
    passphrase_2 = "SupervisorySecretPass2026!"

    trustee_1 = Trustee(
        full_name="W/ro Abebech Tadesse",
        role_title="Board Chairperson",
        email="trustee.chair.test@coop.et",
        public_key_or_token_hash=hash_password(passphrase_1),
        is_active=True,
    )
    trustee_2 = Trustee(
        full_name="W/ro Almaz Bekele",
        role_title="Supervisory Committee Chair",
        email="trustee.supervisory.test@coop.et",
        public_key_or_token_hash=hash_password(passphrase_2),
        is_active=True,
    )
    db_session.add_all([trustee_1, trustee_2])
    await db_session.commit()
    await db_session.refresh(trustee_1)
    await db_session.refresh(trustee_2)

    # 1. Initiate incident
    incident = await break_glass_service.initiate_incident(
        db_session,
        target_user_identifier=admin_user.email,
        initiator_name="Security Auditor",
        initiator_email="auditor@coop.local",
        reason="Admin device lost; locked out of console",
        client_ip="192.168.1.50",
    )
    await db_session.commit()
    await db_session.refresh(incident)

    assert incident.status == BreakGlassStatus.PENDING.value
    exp_at = incident.expires_at if incident.expires_at.tzinfo else incident.expires_at.replace(tzinfo=UTC)
    assert exp_at > datetime.now(UTC)

    # 2. First approval (Trustee 1)
    appr1_res = await break_glass_service.approve_incident(
        db_session,
        incident_identifier=incident.incident_number,
        trustee_identifier=trustee_1.email,
        passphrase=passphrase_1,
        notes="Verified identity via secure board channel",
    )
    await db_session.commit()

    assert appr1_res["status"] == BreakGlassStatus.PENDING.value
    assert appr1_res["approvals_recorded"] == 1
    assert appr1_res["is_quorum_met"] is False
    assert appr1_res["emergency_token"] is None

    # 3. Duplicate approval by Trustee 1 MUST be rejected
    with pytest.raises(BusinessValidationError, match="already approved"):
        await break_glass_service.approve_incident(
            db_session,
            incident_identifier=incident.incident_number,
            trustee_identifier=trustee_1.email,
            passphrase=passphrase_1,
        )

    # 4. Second distinct approval (Trustee 2) satisfies 2-of-3 quorum
    appr2_res = await break_glass_service.approve_incident(
        db_session,
        incident_identifier=incident.incident_number,
        trustee_identifier=trustee_2.email,
        passphrase=passphrase_2,
        notes="Supervisory sign-off confirmed",
    )
    await db_session.commit()

    assert appr2_res["status"] == BreakGlassStatus.APPROVED.value
    assert appr2_res["approvals_recorded"] == 2
    assert appr2_res["is_quorum_met"] is True
    emergency_token = appr2_res["emergency_token"]
    assert emergency_token is not None

    # 5. Execute recovery with emergency token
    new_admin_pass = "BrandNewSecureAdminPass2026!"
    exec_res = await break_glass_service.execute_recovery(
        db_session,
        incident_identifier=incident.incident_number,
        emergency_token=emergency_token,
        new_password=new_admin_pass,
    )
    await db_session.commit()

    assert exec_res["success"] is True

    # Verify admin password rotated
    await db_session.refresh(admin_user)
    assert verify_password(new_admin_pass, admin_user.hashed_password) is True

    # Verify incident status EXECUTED
    await db_session.refresh(incident)
    assert incident.status == BreakGlassStatus.EXECUTED.value
    assert incident.executed_at is not None


@pytest.mark.asyncio
async def test_break_glass_api_endpoints(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Verify /api/v1/break-glass endpoints.
    """
    passphrase_1 = "ChairpersonSecretPass2026!"
    trustee_1 = Trustee(
        full_name="Ato Dawit Yohannes",
        role_title="Legal Counsel",
        email="trustee.legal.api@coop.et",
        public_key_or_token_hash=hash_password(passphrase_1),
        is_active=True,
    )
    db_session.add(trustee_1)
    await db_session.commit()
    await db_session.refresh(trustee_1)

    # 1. Initiate via API
    init_payload = {
        "target_user_identifier": admin_user.email,
        "initiator_name": "Ops Lead",
        "initiator_email": "ops@coop.local",
        "reason": "MFA loss during data center migration",
    }
    resp = await client.post("/api/v1/break-glass/initiate", json=init_payload)
    assert resp.status_code == 201
    inc_data = resp.json()
    incident_id = inc_data["id"]
    incident_number = inc_data["incident_number"]
    assert inc_data["status"] == "PENDING"

    # 2. List trustees
    t_resp = await client.get("/api/v1/break-glass/trustees")
    assert t_resp.status_code == 200
    trustees = t_resp.json()
    assert any(t["email"] == "trustee.legal.api@coop.et" for t in trustees)

    # 3. Approve via API (Trustee 1)
    appr_payload = {
        "trustee_identifier": trustee_1.email,
        "passphrase": passphrase_1,
        "notes": "API approval test",
    }
    appr_resp = await client.post(
        f"/api/v1/break-glass/incidents/{incident_id}/approve",
        json=appr_payload,
    )
    assert appr_resp.status_code == 200
    appr_data = appr_resp.json()
    assert appr_data["status"] == "PENDING"
    assert appr_data["approvals_recorded"] == 1


@pytest.mark.asyncio
async def test_mfa_recovery_deactivated_and_locked_user_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Verify that deactivated/suspended and temporarily locked users cannot redeem
    recovery codes to obtain JWT access tokens (Finding 4 remediation).
    """
    # 1. Setup and enable MFA to generate recovery codes
    setup_data = await mfa_service.setup_mfa(db_session, user_id=admin_user.id)
    secret = setup_data["secret"]
    valid_code = generate_totp_code(secret)
    enable_res = await mfa_service.enable_mfa(
        db_session,
        user_id=admin_user.id,
        secret=secret,
        totp_code=valid_code,
    )
    await db_session.commit()

    recovery_code = enable_res["recovery_codes"][0]

    # 2. Deactivate user -> recovery must be rejected
    admin_user.is_active = False
    await db_session.commit()

    recover_payload = {
        "user_identifier": admin_user.email,
        "password": "admin_pass123",
        "recovery_code": recovery_code,
    }
    resp_deactivated = await client.post("/api/v1/auth/mfa/recover", json=recover_payload)
    assert resp_deactivated.status_code == 401
    assert "inactive or suspended" in str(resp_deactivated.json()["detail"])

    # 3. Reactivate user, but set temporary lockout -> recovery must be rejected
    admin_user.is_active = True
    admin_user.locked_until = datetime.now(UTC) + timedelta(minutes=30)
    await db_session.commit()

    resp_locked = await client.post("/api/v1/auth/mfa/recover", json=recover_payload)
    assert resp_locked.status_code == 401
    assert "temporarily locked" in str(resp_locked.json()["detail"])

    # 4. Clear lockout -> recovery must succeed
    admin_user.locked_until = None
    await db_session.commit()

    resp_success = await client.post("/api/v1/auth/mfa/recover", json=recover_payload)
    assert resp_success.status_code == 200
    token_data = resp_success.json()
    assert "access_token" in token_data
    assert token_data["token_type"] == "bearer"

