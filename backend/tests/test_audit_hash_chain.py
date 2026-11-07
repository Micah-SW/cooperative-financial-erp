"""
Unit and Integration Tests for Audit Hash Chaining, Merkle Checkpoints & Deep Redaction.

Compliance: NIST SP 800-92 / OWASP ASVS
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import (
    audit_service,
    compute_merkle_root,
    sanitize_audit_dict,
    verify_audit_log_integrity,
)
from app.core.enums import AuditAction
from app.models.user import User


@pytest.mark.asyncio
async def test_audit_hash_chain_genesis_and_continuity(db_session: AsyncSession, admin_user: User):
    """
    Verify:
        1. First record (genesis) has sequence_number=1, previous_entry_hash='0'*64.
        2. Subsequent records increment sequence_number monotonically.
        3. Subsequent records have previous_entry_hash == predecessor's entry_hash.
        4. verify_audit_log_integrity returns verified=True.
    """
    # Create 3 audit records
    rec1 = await audit_service.log(
        db_session,
        user_id=admin_user.id,
        action=AuditAction.CREATE,
        entity_type="Member",
        entity_id=uuid.uuid4(),
        new_values={"full_name": "Abebech Tadesse"},
        business_justification="Admitted founding member",
    )
    rec2 = await audit_service.log(
        db_session,
        user_id=admin_user.id,
        action=AuditAction.UPDATE,
        entity_type="Member",
        entity_id=rec1.entity_id,
        old_values={"full_name": "Abebech Tadesse"},
        new_values={"full_name": "W/ro Abebech Tadesse"},
        business_justification="Honorific title update",
    )
    rec3 = await audit_service.log(
        db_session,
        user_id=admin_user.id,
        action=AuditAction.APPROVE,
        entity_type="Expense",
        entity_id=uuid.uuid4(),
        new_values={"amount": "1500.00"},
        approval_metadata={"approved_by": str(admin_user.id), "level": 1},
    )
    await db_session.commit()

    assert rec1.sequence_number == 1
    assert rec1.previous_entry_hash == "0" * 64
    assert len(rec1.entry_hash) == 64

    assert rec2.sequence_number == 2
    assert rec2.previous_entry_hash == rec1.entry_hash
    assert len(rec2.entry_hash) == 64

    assert rec3.sequence_number == 3
    assert rec3.previous_entry_hash == rec2.entry_hash
    assert len(rec3.entry_hash) == 64

    # Verify integrity across the chain
    verify_res = await verify_audit_log_integrity(db_session)
    assert verify_res["verified"] is True
    assert verify_res["total_records"] >= 3
    assert verify_res["errors"] == []


@pytest.mark.asyncio
async def test_audit_hash_chain_tamper_detection(db_session: AsyncSession, admin_user: User):
    """
    Verify tamper detection:
        Directly altering a stored audit log's payload or hashes causes verification to fail.
    """
    rec = await audit_service.log(
        db_session,
        user_id=admin_user.id,
        action=AuditAction.CREATE,
        entity_type="JournalEntry",
        entity_id=uuid.uuid4(),
        new_values={"amount": "50000.00", "memo": "Initial capital"},
    )
    await db_session.commit()

    # Integrity should be pristine before tampering
    res_before = await verify_audit_log_integrity(db_session)
    assert res_before["verified"] is True

    # Tamper with the record's payload directly in the ORM object
    rec.new_values = {"amount": "99999.00", "memo": "Altered capital"}
    await db_session.commit()

    # Re-verify — MUST detect tampering
    res_after = await verify_audit_log_integrity(db_session)
    assert res_after["verified"] is False
    assert any("Tamper detected at seq" in err for err in res_after["errors"])


@pytest.mark.asyncio
async def test_merkle_root_computation_and_checkpoints(db_session: AsyncSession, admin_user: User):
    """
    Verify Merkle root math and checkpoint creation / validation.
    """
    # Test Merkle root function edge cases
    assert compute_merkle_root([]) == ""
    single_hash = "a" * 64
    assert compute_merkle_root([single_hash]) == single_hash

    # Merkle tree with 3 elements (tests duplicate odd pairing)
    h1 = "1" * 64
    h2 = "2" * 64
    h3 = "3" * 64
    root3 = compute_merkle_root([h1, h2, h3])
    assert len(root3) == 64

    # Create records and anchor checkpoint
    for i in range(5):
        await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.CONFIG_CHANGE,
            entity_type="SystemConfig",
            entity_id=uuid.uuid4(),
            new_values={"iteration": i},
        )
    await db_session.commit()

    # Create checkpoint
    cp = await audit_service.create_checkpoint(db_session, user_id=admin_user.id)
    await db_session.commit()

    assert cp.record_count >= 5
    assert len(cp.chain_head_hash) == 64
    assert len(cp.merkle_root_hash) == 64

    # Verify that checkpoints pass verification
    verify_res = await verify_audit_log_integrity(db_session)
    assert verify_res["verified"] is True, f"Errors: {verify_res['errors']}"
    assert verify_res["checkpoints_verified"] >= 1


@pytest.mark.asyncio
async def test_deep_recursive_credential_and_pii_redaction():
    """
    Verify NIST/OWASP deep recursive scrubbing:
        - Exact and compound keys (password, api_key, client_secret, totp_secret)
        - Nested structures (dicts in lists in dicts)
        - String values matching JWT, Bearer tokens, bank account numbers, Ethiopian phones
        - Preservation of non-sensitive keys (account_code, currency_code, idempotency_key)
    """
    payload = {
        "user_profile": {
            "name": "Almaz Bekele",
            "account_code": "1010",
            "currency_code": "ETB",
            "idempotency_key": "idem-12345",
            "password": "ClearTextPassword!",
            "auth_tokens": [
                {"access_token": "secret_access_abc"},
                {"totp_secret": "JBSWY3DPEHPK3PXP"},
            ],
            "nested_pii": {
                "jwt": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNH",
                "auth_header": "Bearer token_xyz_12345",
                "bank_acc": "Bank account is 1000123456789 CBE",
                "phone_eth": "Direct contact +251911223344 for verification",
            },
        },
        "recovery_codes": ["code_1", "code_2"],
    }

    sanitized = sanitize_audit_dict(payload)

    # Exemptions preserved
    assert sanitized["user_profile"]["name"] == "Almaz Bekele"
    assert sanitized["user_profile"]["account_code"] == "1010"
    assert sanitized["user_profile"]["currency_code"] == "ETB"
    assert sanitized["user_profile"]["idempotency_key"] == "idem-12345"

    # Redactions
    assert sanitized["user_profile"]["password"] == "[REDACTED]"
    assert sanitized["user_profile"]["auth_tokens"][0]["access_token"] == "[REDACTED]"
    assert sanitized["user_profile"]["auth_tokens"][1]["totp_secret"] == "[REDACTED]"

    # Pattern redactions inside string values
    nested_str = sanitized["user_profile"]["nested_pii"]
    assert "[REDACTED_JWT]" in nested_str["jwt"]
    assert "Bearer [REDACTED]" in nested_str["auth_header"]
    assert "***6789" in nested_str["bank_acc"]
    assert "[REDACTED_PHONE]" in nested_str["phone_eth"]


@pytest.mark.asyncio
async def test_audit_verification_api_endpoints(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_token: str,
):
    """
    Verify GET /api/v1/audit-logs/verify and POST /api/v1/audit-logs/checkpoints.
    """
    # Create audit record
    await audit_service.log(
        db_session,
        user_id=admin_user.id,
        action=AuditAction.LOGIN,
        entity_type="User",
        entity_id=admin_user.id,
        new_values={"status": "AUTHENTICATED"},
    )
    await db_session.commit()

    headers = {"Authorization": f"Bearer {admin_token}"}

    # Call verify endpoint
    res = await client.get("/api/v1/audit-logs/verify", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["verified"] is True
    assert data["total_records"] >= 1
    assert data["errors"] == []

    # Call checkpoint creation endpoint
    cp_res = await client.post("/api/v1/audit-logs/checkpoints", headers=headers)
    assert cp_res.status_code == 201
    cp_data = cp_res.json()
    assert "merkle_root_hash" in cp_data
    assert "chain_head_hash" in cp_data

    # List checkpoints endpoint
    list_res = await client.get("/api/v1/audit-logs/checkpoints", headers=headers)
    assert list_res.status_code == 200
    list_data = list_res.json()
    assert list_data["total"] >= 1
    assert list_data["items"][0]["id"] == cp_data["id"]
