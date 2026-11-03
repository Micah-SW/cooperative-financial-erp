"""
Adversarial Empirical Challenge Suite for Milestone 5:
RBAC Authorization Rejection Matrix, Security Invariants, Admin Self-Protection, and Secret Redaction.

Authored by: challenger_m5_2
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import SENSITIVE_KEYS, audit_service, sanitize_audit_dict
from app.core.enums import AuditAction, UserRole
from app.core.exceptions import BusinessValidationError
from app.core.security import create_access_token
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.user import UserUpdate
from app.services.auth_service import auth_service

# ==============================================================================
# 1. EXHAUSTIVE RBAC REJECTION MATRIX
# ==============================================================================

@pytest.mark.asyncio
async def test_audit_logs_rbac_matrix(
    client: AsyncClient,
    admin_headers: dict[str, str],
    auditor_headers: dict[str, str],
    officer_headers: dict[str, str],
    treasurer_headers: dict[str, str],
    cashier_headers: dict[str, str],
    member_headers: dict[str, str],
    viewer_headers: dict[str, str],
):
    """
    Assert that /api/v1/audit-logs:
    - ALLOWS: ADMIN, AUDITOR (200 OK)
    - REJECTS: OFFICER, TREASURER, CASHIER, MEMBER, VIEWER (403 FORBIDDEN)
    - REJECTS: unauthenticated and bad token (401 UNAUTHORIZED)
    """
    endpoint = "/api/v1/audit-logs"

    # Permitted roles -> 200 OK
    for role_name, headers in [("ADMIN", admin_headers), ("AUDITOR", auditor_headers)]:
        res = await client.get(endpoint, headers=headers)
        assert res.status_code == 200, f"{role_name} should be permitted to read audit logs, got {res.status_code}"
        assert "items" in res.json()

    # Forbidden roles -> 403 Forbidden
    forbidden_roles = [
        ("OFFICER", officer_headers),
        ("TREASURER", treasurer_headers),
        ("CASHIER", cashier_headers),
        ("MEMBER", member_headers),
        ("VIEWER", viewer_headers),
    ]
    for role_name, headers in forbidden_roles:
        res = await client.get(endpoint, headers=headers)
        assert res.status_code == 403, f"{role_name} MUST be rejected with 403 on {endpoint}, got {res.status_code}"
        assert res.json()["detail"]["error_code"] == "FORBIDDEN"

    # Unauthenticated -> 401 Unauthorized
    res_unauth = await client.get(endpoint)
    assert res_unauth.status_code == 401

    # Tampered / invalid token -> 401 Unauthorized
    res_bad_token = await client.get(endpoint, headers={"Authorization": "Bearer bad.token.value"})
    assert res_bad_token.status_code == 401


@pytest.mark.asyncio
async def test_reports_endpoints_rbac_matrix(
    client: AsyncClient,
    admin_headers: dict[str, str],
    auditor_headers: dict[str, str],
    officer_headers: dict[str, str],
    treasurer_headers: dict[str, str],
    cashier_headers: dict[str, str],
    member_headers: dict[str, str],
    viewer_headers: dict[str, str],
):
    """
    Assert that all report endpoints:
    - /api/v1/reports/trial-balance
    - /api/v1/reports/income-statement
    - /api/v1/reports/member-compliance
    ALLOW: ADMIN, OFFICER, AUDITOR, TREASURER, CASHIER (200 OK)
    REJECT: MEMBER, VIEWER (403 FORBIDDEN)
    REJECT: unauthenticated (401 UNAUTHORIZED)
    """
    endpoints = [
        "/api/v1/reports/trial-balance",
        "/api/v1/reports/income-statement",
        "/api/v1/reports/member-compliance",
    ]

    permitted_roles = [
        ("ADMIN", admin_headers),
        ("OFFICER", officer_headers),
        ("AUDITOR", auditor_headers),
        ("TREASURER", treasurer_headers),
        ("CASHIER", cashier_headers),
    ]
    forbidden_roles = [
        ("MEMBER", member_headers),
        ("VIEWER", viewer_headers),
    ]

    for ep in endpoints:
        for role_name, headers in permitted_roles:
            res = await client.get(ep, headers=headers)
            assert res.status_code == 200, f"{role_name} should be permitted on {ep}, got {res.status_code}"

        for role_name, headers in forbidden_roles:
            res = await client.get(ep, headers=headers)
            assert res.status_code == 403, f"{role_name} MUST be rejected with 403 on {ep}, got {res.status_code}"
            assert res.json()["detail"]["error_code"] == "FORBIDDEN"

        res_unauth = await client.get(ep)
        assert res_unauth.status_code == 401, f"Unauthenticated request to {ep} must return 401"


@pytest.mark.asyncio
async def test_transactions_endpoints_rbac_matrix(
    client: AsyncClient,
    admin_headers: dict[str, str],
    auditor_headers: dict[str, str],
    officer_headers: dict[str, str],
    treasurer_headers: dict[str, str],
    cashier_headers: dict[str, str],
    member_headers: dict[str, str],
    viewer_headers: dict[str, str],
):
    """
    Assert that transaction endpoints:
    - /api/v1/transactions/trial-balance
    - /api/v1/transactions
    ALLOW: ADMIN, OFFICER, AUDITOR, TREASURER, CASHIER (200 OK)
    REJECT: MEMBER, VIEWER (403 FORBIDDEN)
    REJECT: unauthenticated (401 UNAUTHORIZED)
    """
    endpoints = [
        "/api/v1/transactions/trial-balance",
        "/api/v1/transactions",
    ]

    permitted_roles = [
        ("ADMIN", admin_headers),
        ("OFFICER", officer_headers),
        ("AUDITOR", auditor_headers),
        ("TREASURER", treasurer_headers),
        ("CASHIER", cashier_headers),
    ]
    forbidden_roles = [
        ("MEMBER", member_headers),
        ("VIEWER", viewer_headers),
    ]

    for ep in endpoints:
        for role_name, headers in permitted_roles:
            res = await client.get(ep, headers=headers)
            assert res.status_code == 200, f"{role_name} should be permitted on {ep}, got {res.status_code}"

        for role_name, headers in forbidden_roles:
            res = await client.get(ep, headers=headers)
            assert res.status_code == 403, f"{role_name} MUST be rejected with 403 on {ep}, got {res.status_code}"
            assert res.json()["detail"]["error_code"] == "FORBIDDEN"

        res_unauth = await client.get(ep)
        assert res_unauth.status_code == 401, f"Unauthenticated request to {ep} must return 401"


@pytest.mark.asyncio
async def test_users_admin_endpoint_rbac_matrix(
    client: AsyncClient,
    admin_headers: dict[str, str],
    auditor_headers: dict[str, str],
    officer_headers: dict[str, str],
    treasurer_headers: dict[str, str],
    cashier_headers: dict[str, str],
    member_headers: dict[str, str],
    viewer_headers: dict[str, str],
):
    """
    Assert that /api/v1/users is strictly ADMIN-only:
    - ALLOW: ADMIN (200 OK)
    - REJECT: AUDITOR, OFFICER, TREASURER, CASHIER, MEMBER, VIEWER (403 FORBIDDEN)
    - REJECT: unauthenticated (401 UNAUTHORIZED)
    """
    endpoint = "/api/v1/users"

    res_admin = await client.get(endpoint, headers=admin_headers)
    assert res_admin.status_code == 200

    non_admin_roles = [
        ("AUDITOR", auditor_headers),
        ("OFFICER", officer_headers),
        ("TREASURER", treasurer_headers),
        ("CASHIER", cashier_headers),
        ("MEMBER", member_headers),
        ("VIEWER", viewer_headers),
    ]
    for role_name, headers in non_admin_roles:
        res = await client.get(endpoint, headers=headers)
        assert res.status_code == 403, f"{role_name} MUST be rejected on {endpoint}, got {res.status_code}"
        assert res.json()["detail"]["error_code"] == "FORBIDDEN"

    res_unauth = await client.get(endpoint)
    assert res_unauth.status_code == 401


# ==============================================================================
# 2. ADMIN SELF-PROTECTION & LAST ADMIN INVARIANTS
# ==============================================================================

@pytest.mark.asyncio
async def test_admin_cannot_deactivate_or_demote_self_comprehensive(
    client: AsyncClient,
    admin_user: User,
    admin_headers: dict[str, str],
):
    """
    Adversarial verification of admin self-protection:
    Admin cannot deactivate self via /deactivate or PATCH {is_active: false}.
    Admin cannot demote self to any lower role (MEMBER, VIEWER, CASHIER, OFFICER, AUDITOR, TREASURER).
    """
    # 1. Deactivate endpoint targeting self
    res_deact = await client.post(f"/api/v1/users/{admin_user.id}/deactivate", headers=admin_headers)
    assert res_deact.status_code == 422
    assert "cannot deactivate their own account" in res_deact.json()["detail"]["message"].lower()

    # 2. PATCH is_active: False targeting self
    res_patch_deact = await client.patch(
        f"/api/v1/users/{admin_user.id}",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert res_patch_deact.status_code == 422
    assert "cannot deactivate their own account" in res_patch_deact.json()["detail"]["message"].lower()

    # 3. Demote self to all possible inferior roles
    demote_targets = [
        UserRole.MEMBER,
        UserRole.VIEWER,
        UserRole.CASHIER,
        UserRole.OFFICER,
        UserRole.AUDITOR,
        UserRole.TREASURER,
    ]
    for target in demote_targets:
        res_demote = await client.patch(
            f"/api/v1/users/{admin_user.id}",
            json={"role": target.value},
            headers=admin_headers,
        )
        assert res_demote.status_code == 422, f"Self-demotion to {target.value} must fail with 422"
        assert "cannot demote their own account" in res_demote.json()["detail"]["message"].lower()


@pytest.mark.asyncio
async def test_cannot_delete_or_deactivate_sole_active_admin_invariants(
    client: AsyncClient,
    admin_user: User,
    admin_headers: dict[str, str],
    db_session: AsyncSession,
):
    """
    Stress-test the last active administrator protection:
    - Attempting physical deletion via DELETE /api/v1/users/{id} returns 405 Method Not Allowed.
    - If another actor attempts to deactivate or demote the sole active admin, it is strictly blocked.
    """
    # 1. Verification that DELETE HTTP method is not exposed / rejected with 405
    res_del = await client.delete(f"/api/v1/users/{admin_user.id}", headers=admin_headers)
    assert res_del.status_code == 405, f"Physical user deletion must be disallowed (405), got {res_del.status_code}"

    # 2. Verification that sole admin cannot be deactivated or demoted by another actor
    rogue_actor_id = uuid.uuid4()
    with pytest.raises(BusinessValidationError, match="sole remaining active administrator"):
        await auth_service.deactivate_user(
            db_session,
            user_id=admin_user.id,
            actor_id=rogue_actor_id,
        )

    with pytest.raises(BusinessValidationError, match="sole remaining active administrator"):
        await auth_service.update_user(
            db_session,
            user_id=admin_user.id,
            data=UserUpdate(role=UserRole.MEMBER),
            actor_id=rogue_actor_id,
        )


@pytest.mark.asyncio
async def test_deactivated_user_token_is_immediately_rejected(
    client: AsyncClient,
    admin_headers: dict[str, str],
):
    """
    Verify security invariant: when an active user is deactivated, their bearer token
    is immediately rejected on subsequent requests (HTTP 401 User account is inactive).
    """
    # Create active user
    create_payload = {
        "username": f"temp_user_{uuid.uuid4().hex[:6]}",
        "email": f"temp_{uuid.uuid4().hex[:6]}@coop.local",
        "full_name": "Temporary User",
        "role": UserRole.OFFICER.value,
        "password": "Password123!",
    }
    create_res = await client.post("/api/v1/users", json=create_payload, headers=admin_headers)
    assert create_res.status_code == 201
    user_data = create_res.json()
    user_id = user_data["id"]

    # Issue token for this user
    token = create_access_token({"sub": user_id, "username": user_data["username"], "role": user_data["role"]})
    user_headers = {"Authorization": f"Bearer {token}"}

    # Verify user can access permitted endpoint
    probe_res = await client.get("/api/v1/reports/trial-balance", headers=user_headers)
    assert probe_res.status_code == 200

    # Deactivate the user
    deact_res = await client.post(f"/api/v1/users/{user_id}/deactivate", headers=admin_headers)
    assert deact_res.status_code == 200

    # User attempts to query endpoint with existing token -> MUST be rejected with 401
    probe_after_res = await client.get("/api/v1/reports/trial-balance", headers=user_headers)
    assert probe_after_res.status_code == 401
    assert "inactive" in probe_after_res.json()["detail"]["message"].lower()


# ==============================================================================
# 3. SECRET REDACTION & AUDIT TRAIL INVARIANTS
# ==============================================================================

def test_sensitive_keys_comprehensive_coverage():
    """Verify all 8 mandatory sensitive keys from the dispatch are present in SENSITIVE_KEYS."""
    required_keys = [
        "password",
        "token",
        "secret",
        "authorization",
        "key",
        "api_key",
        "refresh_token",
        "credential",
    ]
    for key in required_keys:
        assert key in SENSITIVE_KEYS, f"Required sensitive key '{key}' is missing from SENSITIVE_KEYS"


def test_sanitize_audit_dict_deep_nesting_and_types():
    """
    Stress-test sanitize_audit_dict with deep nested structures, mixed casing,
    lists, tuples, and non-sensitive attributes.
    """
    dirty_payload = {
        "username": "safe_user",
        "amount": Decimal("1500.50"),
        "PASSWORD": "PlaintextPassword123",
        "Api_Key": "super-secret-api-key-value",
        "Authorization": "Bearer eyJhbGciOi...",
        "Secret": "coop-hmac-secret",
        "Key": "private-rsa-key",
        "Refresh_Token": "refresh-token-xyz",
        "Credential": "secret-credential-value",
        "Token": "access-token-abc",
        "nested_dict": {
            "level2": {
                "safe_field": "keep_me",
                "password": "inner_password",
                "nested_list": [
                    {"api_key": "list_api_key", "note": "public note"},
                    {"token": "list_token", "count": 42},
                ],
                "nested_tuple": (
                    {"credential": "tuple_cred"},
                    {"safe_tuple_item": 99},
                ),
            }
        },
    }

    clean = sanitize_audit_dict(dirty_payload)

    # 1. Assert safe fields are intact
    assert clean["username"] == "safe_user"
    assert clean["amount"] == Decimal("1500.50")
    assert clean["nested_dict"]["level2"]["safe_field"] == "keep_me"
    assert clean["nested_dict"]["level2"]["nested_list"][0]["note"] == "public note"
    assert clean["nested_dict"]["level2"]["nested_list"][1]["count"] == 42
    assert clean["nested_dict"]["level2"]["nested_tuple"][1]["safe_tuple_item"] == 99

    # 2. Assert all sensitive keys at root are redacted
    assert clean["PASSWORD"] == "[REDACTED]"
    assert clean["Api_Key"] == "[REDACTED]"
    assert clean["Authorization"] == "[REDACTED]"
    assert clean["Secret"] == "[REDACTED]"
    assert clean["Key"] == "[REDACTED]"
    assert clean["Refresh_Token"] == "[REDACTED]"
    assert clean["Credential"] == "[REDACTED]"
    assert clean["Token"] == "[REDACTED]"

    # 3. Assert deep nested items are redacted
    assert clean["nested_dict"]["level2"]["password"] == "[REDACTED]"
    assert clean["nested_dict"]["level2"]["nested_list"][0]["api_key"] == "[REDACTED]"
    assert clean["nested_dict"]["level2"]["nested_list"][1]["token"] == "[REDACTED]"
    assert clean["nested_dict"]["level2"]["nested_tuple"][0]["credential"] == "[REDACTED]"


@pytest.mark.asyncio
async def test_audit_service_db_persistence_redaction(
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Verify that when audit_service.log() executes and commits, the actual persisted
    database row in `coop.audit_logs` contains [REDACTED] and zero plaintext secrets.
    """
    test_entity_id = uuid.uuid4()
    old_data = {
        "password": "old_raw_password",
        "api_key": "old_raw_key",
        "status": "ACTIVE",
    }
    new_data = {
        "password": "new_raw_password",
        "api_key": "new_raw_key",
        "refresh_token": "new_refresh_token_value",
        "status": "UPDATED",
    }

    log_entry = await audit_service.log(
        db_session,
        user_id=admin_user.id,
        action=AuditAction.CONFIG_CHANGE,
        entity_type="SecurityTestEntity",
        entity_id=test_entity_id,
        old_values=old_data,
        new_values=new_data,
        ip_address="192.168.1.100",
    )
    await db_session.commit()

    # Query the AuditLog directly from the database
    stmt = select(AuditLog).where(AuditLog.id == log_entry.id)
    result = await db_session.execute(stmt)
    persisted = result.scalar_one()

    # Verify old_values in database
    assert persisted.old_values["password"] == "[REDACTED]"
    assert persisted.old_values["api_key"] == "[REDACTED]"
    assert persisted.old_values["status"] == "ACTIVE"
    assert "old_raw_password" not in str(persisted.old_values)
    assert "old_raw_key" not in str(persisted.old_values)

    # Verify new_values in database
    assert persisted.new_values["password"] == "[REDACTED]"
    assert persisted.new_values["api_key"] == "[REDACTED]"
    assert persisted.new_values["refresh_token"] == "[REDACTED]"
    assert persisted.new_values["status"] == "UPDATED"
    assert "new_raw_password" not in str(persisted.new_values)
    assert "new_raw_key" not in str(persisted.new_values)
    assert "new_refresh_token_value" not in str(persisted.new_values)
