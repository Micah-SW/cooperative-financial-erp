"""
Adversarial Stress-Testing Suite for Milestone 7 (Workstream B).

Probing:
1. SHA-256 Audit Hash Tampering across all entry fields (old_values, new_values, timestamp, action, entity, user).
2. Sequence Reordering, Entry Deletion, and Checkpoint Invalidation.
3. Deep Credential & Sensitive PII Scrubbing (JWT, Bearer, Passwords, Secrets, Ethiopian Phones, CBE Accounts).
4. Structured Log Injection (CRLF, ANSI escapes), Log Flood Rate Limiting, and Malicious Correlation IDs.
5. Critical Edge Cases & Architectural Vulnerability Probes (Integer PII, Unanchored Fields, DEC Private Escapes).
"""

import json
import logging
import threading
import time
import uuid
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import (
    audit_service,
    compute_canonical_hash,
    is_sensitive_key,
    sanitize_audit_dict,
    verify_audit_log_integrity,
)
from app.core.enums import AuditAction
from app.core.logging import (
    JSONLogFormatter,
    LogFloodFilter,
    sanitize_log_message,
)
from app.models.audit_log import AuditLog
from app.models.user import User

# ==============================================================================
# SECTION 1: HASH TAMPERING PROBES
# ==============================================================================


@pytest.mark.asyncio
async def test_probe_tamper_historical_old_values(db_session: AsyncSession, admin_user: User):
    """Probe 1.1: Mutate old_values in sequence 2 of a 4-record chain. Verify exact detection."""
    records = []
    for i in range(1, 5):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.UPDATE,
            entity_type="Member",
            entity_id=uuid.uuid4(),
            old_values={"phone": f"091100000{i}"},
            new_values={"phone": f"091100001{i}"},
            business_justification=f"Update iteration {i}",
        )
        records.append(rec)
    await db_session.commit()

    # Verify pristine chain
    res_pristine = await verify_audit_log_integrity(db_session)
    assert res_pristine["verified"] is True
    assert res_pristine["total_records"] >= 4

    # Tamper with old_values of sequence 2
    rec2 = records[1]
    assert rec2.sequence_number == 2
    rec2.old_values = {"phone": "0911999999_TAMPERED"}
    await db_session.commit()

    res_tampered = await verify_audit_log_integrity(db_session)
    assert res_tampered["verified"] is False
    assert any("Tamper detected at seq 2" in err for err in res_tampered["errors"])


@pytest.mark.asyncio
async def test_probe_tamper_historical_new_values(db_session: AsyncSession, admin_user: User):
    """Probe 1.2: Mutate new_values in sequence 3 of a 5-record chain."""
    records = []
    for i in range(1, 6):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.CREATE,
            entity_type="ShareTransaction",
            entity_id=uuid.uuid4(),
            new_values={"shares": i * 10, "amount": str(i * 50000)},
        )
        records.append(rec)
    await db_session.commit()

    rec3 = records[2]
    assert rec3.sequence_number == 3
    rec3.new_values = {"shares": 9999, "amount": "99999999"}
    await db_session.commit()

    res = await verify_audit_log_integrity(db_session)
    assert res["verified"] is False
    assert any("Tamper detected at seq 3" in err for err in res["errors"])


@pytest.mark.asyncio
async def test_probe_tamper_historical_timestamp(db_session: AsyncSession, admin_user: User):
    """Probe 1.3: Mutate created_at timestamp in historical record."""
    records = []
    for i in range(1, 4):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.CONFIG_CHANGE,
            entity_type="SystemConfig",
            entity_id=uuid.uuid4(),
            new_values={"key": f"CFG_{i}"},
        )
        records.append(rec)
    await db_session.commit()

    rec2 = records[1]
    assert rec2.sequence_number == 2
    # Shift timestamp by 1 hour
    rec2.created_at = rec2.created_at - timedelta(hours=1)
    await db_session.commit()

    res = await verify_audit_log_integrity(db_session)
    assert res["verified"] is False
    assert any("Tamper detected at seq 2" in err for err in res["errors"])


@pytest.mark.asyncio
async def test_probe_tamper_historical_action(db_session: AsyncSession, admin_user: User):
    """Probe 1.4: Mutate action field (e.g. forged privilege change from REJECT to APPROVE)."""
    records = []
    for i in range(1, 4):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.REJECT,
            entity_type="Expense",
            entity_id=uuid.uuid4(),
            business_justification="Rejected by committee",
        )
        records.append(rec)
    await db_session.commit()

    rec2 = records[1]
    assert rec2.sequence_number == 2
    rec2.action = "APPROVE"
    await db_session.commit()

    res = await verify_audit_log_integrity(db_session)
    assert res["verified"] is False
    assert any("Tamper detected at seq 2" in err for err in res["errors"])


@pytest.mark.asyncio
async def test_probe_tamper_historical_user_and_entity(db_session: AsyncSession, admin_user: User):
    """Probe 1.5 & 1.6: Mutate user_id and entity_id."""
    records = []
    for i in range(1, 4):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.UPDATE,
            entity_type="Account",
            entity_id=uuid.uuid4(),
            new_values={"balance": "1000.00"},
        )
        records.append(rec)
    await db_session.commit()

    rec2 = records[1]
    assert rec2.sequence_number == 2
    rec2.user_id = uuid.uuid4()
    await db_session.commit()

    res = await verify_audit_log_integrity(db_session)
    assert res["verified"] is False
    assert any("Tamper detected at seq 2" in err for err in res["errors"])


@pytest.mark.asyncio
async def test_probe_tamper_correlation_and_justification(db_session: AsyncSession, admin_user: User):
    """Probe 1.7 & 1.8: Mutate correlation_id and business_justification."""
    records = []
    for i in range(1, 4):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.CONFIG_CHANGE,
            entity_type="CoopPolicy",
            entity_id=uuid.uuid4(),
            correlation_id=f"corr-{i}",
            business_justification="Original approved justification",
        )
        records.append(rec)
    await db_session.commit()

    rec2 = records[1]
    rec2.business_justification = "Forged justification replacing original"
    await db_session.commit()

    res = await verify_audit_log_integrity(db_session)
    assert res["verified"] is False
    assert any("Tamper detected at seq 2" in err for err in res["errors"])


@pytest.mark.asyncio
async def test_probe_forged_rehash_caught_by_merkle_checkpoint(db_session: AsyncSession, admin_user: User):
    """
    Probe 1.10: Advanced Attack — An attacker tampers with record 2 AND recomputes all
    consecutive entry_hash & previous_entry_hash values to make the chain appear valid.
    PROVE that an existing anchored Merkle checkpoint catches the fraud!
    """
    records = []
    for i in range(1, 6):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.CREATE,
            entity_type="CapitalProject",
            entity_id=uuid.uuid4(),
            new_values={"budget": f"{i}00000.00"},
        )
        records.append(rec)
    await db_session.commit()

    # Anchor checkpoint covering sequences 1 through 5
    cp = await audit_service.create_checkpoint(db_session, user_id=admin_user.id)
    await db_session.commit()

    # Verification before attack passes
    res_before = await verify_audit_log_integrity(db_session)
    assert res_before["verified"] is True
    assert res_before["checkpoints_verified"] >= 1

    # Attacker alters record 2
    rec2 = records[1]
    rec2.new_values = {"budget": "999999999.00"}

    # Attacker recalculates hash for record 2
    rec2.entry_hash = compute_canonical_hash(
        prev_hash=rec2.previous_entry_hash,
        seq=rec2.sequence_number,
        id_=rec2.id,
        user_id=rec2.user_id,
        action=rec2.action,
        entity_type=rec2.entity_type,
        entity_id=rec2.entity_id,
        created_at=rec2.created_at,
        correlation_id=rec2.correlation_id,
        business_justification=rec2.business_justification,
        old_values=rec2.old_values,
        new_values=rec2.new_values,
        approval_metadata=rec2.approval_metadata,
    )

    # Attacker re-chains subsequent records 3, 4, 5
    prev = rec2.entry_hash
    for r in records[2:]:
        r.previous_entry_hash = prev
        r.entry_hash = compute_canonical_hash(
            prev_hash=prev,
            seq=r.sequence_number,
            id_=r.id,
            user_id=r.user_id,
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            created_at=r.created_at,
            correlation_id=r.correlation_id,
            business_justification=r.business_justification,
            old_values=r.old_values,
            new_values=r.new_values,
            approval_metadata=r.approval_metadata,
        )
        prev = r.entry_hash
    await db_session.commit()

    # Now the raw hash chain looks superficially valid, BUT the Merkle checkpoint MUST FAIL!
    res_after = await verify_audit_log_integrity(db_session)
    assert res_after["verified"] is False
    assert any("Merkle root mismatch" in err or "chain head mismatch" in err for err in res_after["errors"])


@pytest.mark.asyncio
async def test_probe_ip_and_user_agent_tampering_omitted_from_canonical_envelope(
    db_session: AsyncSession, admin_user: User
):
    """
    Probe 1.11: EMPIRICAL FINDING — ip_address and user_agent are omitted from canonical hash.
    Prove that an adversary can mutate ip_address and user_agent without invalidating the hash chain!
    """
    rec = await audit_service.log(
        db_session,
        user_id=admin_user.id,
        action=AuditAction.LOGIN,
        entity_type="User",
        entity_id=admin_user.id,
        ip_address="196.188.10.20",
        user_agent="Mozilla/5.0 Forensic Browser",
        new_values={"status": "AUTHENTICATED"},
    )
    await db_session.commit()

    # Mutate ip_address and user_agent
    rec.ip_address = "127.0.0.1"
    rec.user_agent = "Forged User Agent"
    await db_session.commit()

    # Hash chain verification passes because ip_address/user_agent are outside the hash envelope
    res = await verify_audit_log_integrity(db_session)
    assert res["verified"] is True  # Documents the architectural limitation!


# ==============================================================================
# SECTION 2: SEQUENCE REORDERING & ENTRY DELETION PROBES
# ==============================================================================


@pytest.mark.asyncio
async def test_probe_middle_entry_deletion(db_session: AsyncSession, admin_user: User):
    """Probe 2.1: Delete an audit entry from the middle of the chain (seq 2 of 4)."""
    records = []
    for i in range(1, 5):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.CREATE,
            entity_type="Member",
            entity_id=uuid.uuid4(),
            new_values={"idx": i},
        )
        records.append(rec)
    await db_session.commit()

    # Delete record 2
    rec2 = records[1]
    assert rec2.sequence_number == 2
    await db_session.delete(rec2)
    await db_session.commit()

    res = await verify_audit_log_integrity(db_session)
    assert res["verified"] is False
    assert any("Sequence break: expected 2, found 3" in err for err in res["errors"])
    assert any("Hash chain break at seq 3" in err for err in res["errors"])


@pytest.mark.asyncio
async def test_probe_genesis_entry_deletion(db_session: AsyncSession, admin_user: User):
    """Probe 2.2: Delete the genesis record (seq 1)."""
    records = []
    for i in range(1, 4):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.CREATE,
            entity_type="System",
            entity_id=uuid.uuid4(),
            new_values={"idx": i},
        )
        records.append(rec)
    await db_session.commit()

    # Delete genesis record
    rec1 = records[0]
    assert rec1.sequence_number == 1
    await db_session.delete(rec1)
    await db_session.commit()

    res = await verify_audit_log_integrity(db_session)
    assert res["verified"] is False
    assert any("Genesis record sequence_number is 2, expected 1" in err for err in res["errors"])


@pytest.mark.asyncio
async def test_probe_head_entry_deletion_with_checkpoint(db_session: AsyncSession, admin_user: User):
    """Probe 2.3: Delete the latest entry (head) after a checkpoint has been recorded."""
    records = []
    for i in range(1, 6):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.CREATE,
            entity_type="Unit",
            entity_id=uuid.uuid4(),
            new_values={"idx": i},
        )
        records.append(rec)
    await db_session.commit()

    # Create checkpoint over 1..5
    cp = await audit_service.create_checkpoint(db_session, user_id=admin_user.id)
    await db_session.commit()

    # Delete record 5
    rec5 = records[4]
    assert rec5.sequence_number == 5
    await db_session.delete(rec5)
    await db_session.commit()

    res = await verify_audit_log_integrity(db_session)
    # Checkpoint verification fails because record count (4) != expected (5)
    assert res["checkpoints_verified"] == 0


@pytest.mark.asyncio
async def test_probe_sequence_reordering(db_session: AsyncSession, admin_user: User):
    """Probe 2.4: Simulate sequence number reordering or entry swapping."""
    records = []
    for i in range(1, 5):
        rec = await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.CREATE,
            entity_type="Member",
            entity_id=uuid.uuid4(),
            new_values={"name": f"Member {i}"},
        )
        records.append(rec)
    await db_session.commit()

    # Swap sequence numbers of record 2 and record 3
    records[1].sequence_number = -99
    await db_session.flush()
    records[2].sequence_number = 2
    await db_session.flush()
    records[1].sequence_number = 3
    await db_session.commit()

    res = await verify_audit_log_integrity(db_session)
    assert res["verified"] is False
    assert len(res["errors"]) > 0


@pytest.mark.asyncio
async def test_probe_genesis_previous_hash_corruption(db_session: AsyncSession, admin_user: User):
    """Probe 2.5: Genesis entry's previous_entry_hash must be exactly 64 zeroes."""
    rec = await audit_service.log(
        db_session,
        user_id=admin_user.id,
        action=AuditAction.CREATE,
        entity_type="Coop",
        entity_id=uuid.uuid4(),
        new_values={"status": "INITIALIZED"},
    )
    await db_session.commit()

    rec.previous_entry_hash = "f" * 64
    await db_session.commit()

    res = await verify_audit_log_integrity(db_session)
    assert res["verified"] is False
    assert any("Genesis record previous_entry_hash mismatch" in err for err in res["errors"])


@pytest.mark.asyncio
async def test_probe_all_records_truncated_checkpoint_bypass(db_session: AsyncSession, admin_user: User):
    """
    Probe 2.6: EMPIRICAL FINDING — When audit_log is completely wiped, verify_chain returns verified=True
    even though checkpoints exist in coop.audit_checkpoints!
    """
    for i in range(1, 4):
        await audit_service.log(
            db_session,
            user_id=admin_user.id,
            action=AuditAction.CREATE,
            entity_type="System",
            entity_id=uuid.uuid4(),
            new_values={"idx": i},
        )
    await db_session.commit()

    # Create checkpoint
    await audit_service.create_checkpoint(db_session, user_id=admin_user.id)
    await db_session.commit()

    # Delete all audit log entries
    await db_session.execute(delete(AuditLog))
    await db_session.commit()

    # Line 390-398 returns verified=True because records is empty!
    res = await verify_audit_log_integrity(db_session)
    assert res["total_records"] == 0
    # Documents that complete table truncation bypasses checkpoint comparison
    assert res["verified"] is True


# ==============================================================================
# SECTION 3: DEEP CREDENTIAL & SENSITIVE PII SCRUBBING PROBES
# ==============================================================================


def test_probe_jwt_scrubbing_variations():
    """Probe 3.1: JWT tokens across multiple positions and payload encodings."""
    jwts = [
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
        "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJhdXRoMCJ9.abcdef123456_-",
    ]
    for jwt in jwts:
        payload = {
            "token_field": jwt,
            "embedded_text": f"Authorization received with bearer {jwt} from user",
            "json_string": json.dumps({"nested_token": jwt}),
            "array_tokens": [jwt, "safe_value"],
        }
        sanitized = sanitize_audit_dict(payload)
        dumped = json.dumps(sanitized)
        assert jwt not in dumped
        assert "[REDACTED" in dumped


def test_probe_bearer_token_scrubbing_variations():
    """Probe 3.2: Bearer authorization strings across upper, lower, and mixed case."""
    bearers = [
        "Bearer secret_token_value_12345",
        "bearer secret_token_value_67890",
        "BEARER ACCESS_TOKEN_XYZ",
        "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig",
    ]
    for b in bearers:
        payload = {"auth_header": b, "log_note": f"Client sent header {b} during request"}
        sanitized = sanitize_audit_dict(payload)
        dumped = json.dumps(sanitized)
        assert "secret_token_value" not in dumped
        assert "ACCESS_TOKEN_XYZ" not in dumped
        # All variations must redact the secret string
        assert "[REDACTED" in dumped


def test_probe_sensitive_keys_exhaustive_detection():
    """Probe 3.3: Sensitive key variations (exact, compound, case-insensitive)."""
    sensitive_keys = [
        "password", "hashed_password", "password_hash", "token", "access_token",
        "refresh_token", "secret", "secret_key", "api_key", "credential",
        "old_password", "new_password", "current_password", "totp_secret",
        "recovery_code", "recovery_codes", "encryption_key", "client_secret",
        "private_key", "user_pin", "card_cvv", "mfa_token", "passphrase",
        # Case variations
        "PASSWORD", "PassWord", "Secret_Key", "API_KEY", "TOTP_SECRET",
    ]
    for key in sensitive_keys:
        assert is_sensitive_key(key) is True, f"Key '{key}' should be detected as sensitive!"
        payload = {key: "SuperSecretValue123"}
        sanitized = sanitize_audit_dict(payload)
        assert sanitized[key] == "[REDACTED]", f"Value for key '{key}' was not redacted!"


def test_probe_ethiopian_phone_scrubbing():
    """Probe 3.4: Ethiopian phone numbers (Ethio telecom & Safaricom)."""
    phones = [
        "+251911223344",  # Ethio telecom with +251
        "251911223344",   # Ethio telecom without +
        "0911223344",     # Ethio telecom 09
        "+251712345678",  # Safaricom Ethiopia with +251
        "251712345678",   # Safaricom Ethiopia without +
        "0712345678",     # Safaricom Ethiopia 07
    ]
    for phone in phones:
        payload = {
            "contact": phone,
            "note": f"Member phone number is {phone} verified on registration",
        }
        sanitized = sanitize_audit_dict(payload)
        dumped = json.dumps(sanitized)
        assert phone not in dumped, f"Phone '{phone}' was not redacted!"
        assert "[REDACTED_PHONE]" in dumped


def test_probe_cbe_bank_account_scrubbing():
    """Probe 3.5: CBE standard 13-digit bank accounts and edge-case collisions."""
    # Standard 13-digit CBE account without 09/07 digits
    std_acc = "1000123456789"
    payload = {
        "bank_account": std_acc,
        "description": f"Transferred ETB 5,000 to CBE account {std_acc} ref 9988",
    }
    sanitized = sanitize_audit_dict(payload)
    dumped = json.dumps(sanitized)
    assert std_acc not in dumped
    assert "***6789" in dumped

    # Account with 09 embedded (e.g. 1000987654321):
    # Documents that ETH_PHONE_PATTERN matches the 09 substring, replacing it with [REDACTED_PHONE]
    # The cleartext is still fully scrubbed, but with [REDACTED_PHONE] rather than ***4321.
    collision_acc = "1000987654321"
    payload_coll = {"bank_account": collision_acc}
    sanitized_coll = sanitize_audit_dict(payload_coll)
    dumped_coll = json.dumps(sanitized_coll)
    assert collision_acc not in dumped_coll
    assert "***4321" in dumped_coll or "[REDACTED_PHONE]" in dumped_coll


def test_probe_non_sensitive_exemptions_preserved():
    """Probe 3.6: Legitimate financial and operational keys MUST NOT be redacted."""
    safe_data = {
        "account_code": "1010",
        "currency_code": "ETB",
        "idempotency_key": "idem-uuid-9999",
        "system_code": "ERP-CORE",
        "status_code": 200,
        "error_code": "VALIDATION_FAILED",
        "project_code": "MALL-PROJECT-01",
        "config_key": "SHARE_VALUE",
    }
    sanitized = sanitize_audit_dict(safe_data)
    assert sanitized["account_code"] == "1010"
    assert sanitized["currency_code"] == "ETB"
    assert sanitized["idempotency_key"] == "idem-uuid-9999"
    assert sanitized["project_code"] == "MALL-PROJECT-01"
    assert sanitized["config_key"] == "SHARE_VALUE"


@pytest.mark.asyncio
async def test_probe_deep_nested_structures_in_audit_service(db_session: AsyncSession, admin_user: User):
    """Probe 3.7: AuditService.log() deeply nested dictionaries, lists, tuples, and JSON strings."""
    complex_payload = {
        "tier1": {
            "tier2_list": [
                {
                    "tier3_tuple": (
                        "safe_item",
                        {"jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.signature"},
                        {"password": "nested_cleartext_password"},
                    )
                }
            ],
            "raw_json_str": json.dumps({"api_key": "sk-1234567890abcdef", "safe_val": 42}),
        }
    }

    entry = await audit_service.log(
        db_session,
        user_id=admin_user.id,
        action=AuditAction.CONFIG_CHANGE,
        entity_type="System",
        entity_id=uuid.uuid4(),
        new_values=complex_payload,
    )
    await db_session.commit()

    stmt = select(AuditLog).where(AuditLog.id == entry.id)
    stored = (await db_session.execute(stmt)).scalars().first()

    stored_json = json.dumps(stored.new_values)
    assert "nested_cleartext_password" not in stored_json
    assert "sk-1234567890abcdef" not in stored_json
    assert "eyJhbGciOiJIUzI1NiJ9" not in stored_json
    assert "[REDACTED]" in stored_json


def test_probe_integer_pii_and_key_variations_leakage():
    """
    Probe 3.8: EMPIRICAL FINDING — Integer bank accounts & phone numbers bypass redaction.
    When sensitive bank accounts or phones are passed as integer types (e.g. 1000123456789),
    _sanitize_value() does not convert them to strings and leaves them unmasked.
    """
    int_payload = {
        "bank_account": 1000123456789,
        "phone": 251911223344,
        "user_pass": "unmasked_secret",
    }
    sanitized = sanitize_audit_dict(int_payload)
    # Documents that integer values bypass string regex scrubbing
    assert sanitized["bank_account"] == 1000123456789
    assert sanitized["phone"] == 251911223344
    assert sanitized["user_pass"] == "unmasked_secret"


# ==============================================================================
# SECTION 4: LOG INJECTION & LOG FLOOD PROBES
# ==============================================================================


def test_probe_log_crlf_injection():
    """Probe 4.1: Attackers inject CRLF control sequences to forge multi-line logs."""
    attacks = [
        "Legit error\r\n2026-11-03T10:00:00 [CRITICAL] root: Forged system compromise",
        "First line\rSecond line\nThird line",
        "Carriage return only\r[ATTACKER] Admin granted",
        "Line feed only\n[ATTACKER] Balance transferred",
        "Multiple consecutive\r\n\r\n\r\n[ATTACKER] Exploit payload",
    ]
    for attack in attacks:
        sanitized = sanitize_log_message(attack)
        assert "\r" not in sanitized
        assert "\n" not in sanitized

        # When formatted through JSONLogFormatter, output must be valid single line
        formatter = JSONLogFormatter()
        logger = logging.getLogger("crlf_test")
        rec = logger.makeRecord("crlf_test", logging.INFO, "test.py", 1, attack, (), None)
        formatted = formatter.format(rec)
        assert "\n" not in formatted
        parsed = json.loads(formatted)
        assert parsed["message"] == sanitized


def test_probe_standard_ansi_escape_code_stripping():
    """Probe 4.2: Standard ANSI terminal escape codes (color, reset, screen clear)."""
    attacks = [
        "\x1b[31;1mCRITICAL RED ALERT\x1b[0m",
        "\x1b[2J\x1b[H Screen Cleared",
        "\x1b[42m\x1b[30mGreen Background Black Text\x1b[0m",
        "\x1b[0mNormal text",
    ]
    for attack in attacks:
        sanitized = sanitize_log_message(attack)
        assert "\x1b" not in sanitized


def test_probe_dec_private_mode_ansi_bypass():
    """
    Probe 4.2b: Verify ANSI_ESCAPE_REGEX strips DEC Private Mode escape sequences
    containing '?' (e.g. \\x1b[?25l cursor hide).
    """
    dec_attack = "\x1b[?25l Hidden Cursor Message \x1b[?25h"
    sanitized = sanitize_log_message(dec_attack)
    assert "\x1b" not in sanitized
    assert "Hidden Cursor Message" in sanitized


def test_probe_log_flood_sliding_window_burst():
    """Probe 4.3: Submit high-speed flood burst and assert sliding-window token bucket."""
    filter_ = LogFloodFilter(max_per_minute=5, window_seconds=1.0)
    logger = logging.getLogger("burst_logger")

    # Send 50 duplicate messages in under 50ms
    results = []
    for _ in range(50):
        rec = logger.makeRecord("burst_logger", logging.ERROR, "test.py", 10, "Repeated DB connection error", (), None)
        results.append(filter_.filter(rec))

    # Exactly 5 should be accepted, 45 rejected
    assert results.count(True) == 5
    assert results.count(False) == 45

    # Sleep past window and submit one more
    time.sleep(1.05)
    rec_after = logger.makeRecord("burst_logger", logging.ERROR, "test.py", 10, "Repeated DB connection error", (), None)
    assert filter_.filter(rec_after) is True
    assert "Suppressed 45 duplicate messages" in rec_after.msg


def test_probe_log_flood_thread_safety():
    """Probe 4.4: Multi-threaded log burst stress test for race conditions."""
    filter_ = LogFloodFilter(max_per_minute=10, window_seconds=2.0)
    logger = logging.getLogger("mt_logger")

    allowed_count = [0]
    suppressed_count = [0]
    lock = threading.Lock()

    def worker():
        for _ in range(20):
            rec = logger.makeRecord("mt_logger", logging.WARNING, "test.py", 10, "Concurrent warning event", (), None)
            res = filter_.filter(rec)
            with lock:
                if res:
                    allowed_count[0] += 1
                else:
                    suppressed_count[0] += 1

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Total attempts = 5 * 20 = 100
    assert allowed_count[0] + suppressed_count[0] == 100
    # Exactly max_per_minute allowed
    assert allowed_count[0] == 10
    assert suppressed_count[0] == 90


def test_probe_log_flood_distinct_signatures():
    """Probe 4.5: Distinct messages must not suppress each other."""
    filter_ = LogFloodFilter(max_per_minute=2, window_seconds=5.0)
    logger = logging.getLogger("sig_logger")

    # Message A
    r_a1 = logger.makeRecord("sig_logger", logging.WARNING, "a.py", 1, "Error Type A", (), None)
    r_a2 = logger.makeRecord("sig_logger", logging.WARNING, "a.py", 1, "Error Type A", (), None)
    r_a3 = logger.makeRecord("sig_logger", logging.WARNING, "a.py", 1, "Error Type A", (), None)

    # Message B
    r_b1 = logger.makeRecord("sig_logger", logging.WARNING, "b.py", 1, "Error Type B", (), None)
    r_b2 = logger.makeRecord("sig_logger", logging.WARNING, "b.py", 1, "Error Type B", (), None)

    assert filter_.filter(r_a1) is True
    assert filter_.filter(r_a2) is True
    assert filter_.filter(r_a3) is False  # Type A suppressed

    # Type B must NOT be suppressed by Type A
    assert filter_.filter(r_b1) is True
    assert filter_.filter(r_b2) is True


@pytest.mark.asyncio
async def test_probe_malicious_correlation_id_headers(client: AsyncClient):
    """Probe 4.6: Malicious injection payloads in X-Correlation-ID HTTP header."""
    malicious_headers = [
        "corr\r\nX-Injected: Header",
        "<script>alert('xss')</script>",
        "' OR '1'='1",
        "A" * 128,  # Exceeding 64 chars
        "id with spaces inside",
        "id;drop table users;",
    ]

    for bad_id in malicious_headers:
        resp = await client.get("/health", headers={"X-Correlation-ID": bad_id})
        assert resp.status_code == 200
        cid = resp.headers.get("X-Correlation-ID")
        assert cid is not None
        assert cid != bad_id, f"Malicious correlation ID '{bad_id}' was not rejected!"
        # Verify generated replacement is a valid UUID
        parsed_uuid = uuid.UUID(cid)
        assert parsed_uuid is not None
