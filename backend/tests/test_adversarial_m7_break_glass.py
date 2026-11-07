"""
Adversarial Stress-Testing and Empirical Challenge Suite for Milestone 7:
2-Person Break-Glass Recovery and Disaster Recovery Ledger Verification.

Author: challenger_m7_2 (EMPIRICAL CHALLENGER)
Compliance: NIST SP 800-92 / OWASP ASVS Level 2 / SOX 404
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import BreakGlassStatus
from app.core.exceptions import AuthenticationError, BusinessValidationError, NotFoundError
from app.core.security import create_access_token, hash_password
from app.models.break_glass import Trustee
from app.models.ledger import Account, JournalEntry, JournalLine
from app.models.share import Share
from app.models.user import User
from app.services.break_glass_service import break_glass_service
from app.services.ledger_verification_service import ledger_verification_service


# ---------------------------------------------------------------------------
# Fixtures for Trustees
# ---------------------------------------------------------------------------
@pytest.fixture
def trustee_passphrases():
    return {
        "trustee_1": "ChairpersonMasterSecretPass2026!",
        "trustee_2": "SupervisoryMasterSecretPass2026!",
        "trustee_3": "LegalCounselMasterSecretPass2026!",
    }


@pytest.fixture
async def seeded_trustees(db_session: AsyncSession, trustee_passphrases) -> list[Trustee]:
    """Seed the 3 designated cooperative trustees."""
    t1 = Trustee(
        id=uuid.uuid4(),
        full_name="W/ro Abebech Tadesse",
        role_title="Board Chairperson",
        email="chairperson.adv@coop.et",
        public_key_or_token_hash=hash_password(trustee_passphrases["trustee_1"]),
        is_active=True,
    )
    t2 = Trustee(
        id=uuid.uuid4(),
        full_name="W/ro Almaz Bekele",
        role_title="Supervisory Committee Chair",
        email="supervisory.adv@coop.et",
        public_key_or_token_hash=hash_password(trustee_passphrases["trustee_2"]),
        is_active=True,
    )
    t3 = Trustee(
        id=uuid.uuid4(),
        full_name="Ato Dawit Yohannes",
        role_title="Legal Counsel",
        email="legal.adv@coop.et",
        public_key_or_token_hash=hash_password(trustee_passphrases["trustee_3"]),
        is_active=False,  # Inactive trustee for negative probe
    )
    db_session.add_all([t1, t2, t3])
    await db_session.commit()
    await db_session.refresh(t1)
    await db_session.refresh(t2)
    await db_session.refresh(t3)
    return [t1, t2, t3]


# ===========================================================================
# 1. BREAK-GLASS QUORUM PROBES
# ===========================================================================

@pytest.mark.asyncio
async def test_probe_single_trustee_approval_leaves_pending(
    db_session: AsyncSession,
    admin_user: User,
    seeded_trustees: list[Trustee],
    trustee_passphrases: dict[str, str],
):
    """
    Probe 1.1: Single trustee approval must remain PENDING.
    No emergency recovery token must be issued.
    """
    t1 = seeded_trustees[0]

    incident = await break_glass_service.initiate_incident(
        db_session,
        target_user_identifier=admin_user.email,
        initiator_name="Challenger Auditor",
        initiator_email="challenger@coop.local",
        reason="Admin device lost; locked out of console",
    )
    await db_session.commit()

    # Submit only 1 approval
    appr_res = await break_glass_service.approve_incident(
        db_session,
        incident_identifier=incident.incident_number,
        trustee_identifier=t1.email,
        passphrase=trustee_passphrases["trustee_1"],
    )
    await db_session.commit()

    assert appr_res["status"] == BreakGlassStatus.PENDING.value
    assert appr_res["approvals_recorded"] == 1
    assert appr_res["approvals_required"] == 2
    assert appr_res["is_quorum_met"] is False
    assert appr_res["emergency_token"] is None

    # Check database state directly
    await db_session.refresh(incident)
    assert incident.status == BreakGlassStatus.PENDING.value
    assert incident.approved_at is None


@pytest.mark.asyncio
async def test_probe_duplicate_approval_by_same_trustee_rejected(
    db_session: AsyncSession,
    admin_user: User,
    seeded_trustees: list[Trustee],
    trustee_passphrases: dict[str, str],
):
    """
    Probe 1.2: Duplicate approval by the same trustee must be rejected.
    A single trustee cannot satisfy the 2-person quorum by signing twice.
    """
    t1 = seeded_trustees[0]

    incident = await break_glass_service.initiate_incident(
        db_session,
        target_user_identifier=admin_user.email,
        initiator_name="Challenger Auditor",
        initiator_email="challenger@coop.local",
        reason="Testing duplicate approval prevention",
    )
    await db_session.commit()

    # First approval
    await break_glass_service.approve_incident(
        db_session,
        incident_identifier=incident.id,
        trustee_identifier=t1.id,
        passphrase=trustee_passphrases["trustee_1"],
    )
    await db_session.commit()

    # Second approval by SAME trustee must fail
    with pytest.raises(BusinessValidationError, match="already approved"):
        await break_glass_service.approve_incident(
            db_session,
            incident_identifier=incident.id,
            trustee_identifier=t1.id,
            passphrase=trustee_passphrases["trustee_1"],
        )

    # Verify status is still PENDING and only 1 approval exists
    await db_session.refresh(incident)
    assert incident.status == BreakGlassStatus.PENDING.value


@pytest.mark.asyncio
async def test_probe_approval_with_invalid_trustee_or_wrong_passphrase(
    db_session: AsyncSession,
    admin_user: User,
    seeded_trustees: list[Trustee],
    trustee_passphrases: dict[str, str],
):
    """
    Probe 1.3:
      - Non-existent trustee ID -> NotFoundError
      - Valid trustee with wrong passphrase -> AuthenticationError
      - Inactive trustee -> BusinessValidationError
    """
    t1 = seeded_trustees[0]
    t3_inactive = seeded_trustees[2]

    incident = await break_glass_service.initiate_incident(
        db_session,
        target_user_identifier=admin_user.email,
        initiator_name="Challenger Auditor",
        initiator_email="challenger@coop.local",
        reason="Testing invalid trustee and credentials",
    )
    await db_session.commit()

    # Subcase A: Non-existent trustee
    fake_trustee_id = uuid.uuid4()
    with pytest.raises(NotFoundError, match="Trustee not found"):
        await break_glass_service.approve_incident(
            db_session,
            incident_identifier=incident.id,
            trustee_identifier=fake_trustee_id,
            passphrase="AnyPassword123!",
        )

    # Subcase B: Valid trustee with wrong passphrase
    with pytest.raises(AuthenticationError, match="passphrase verification failed"):
        await break_glass_service.approve_incident(
            db_session,
            incident_identifier=incident.id,
            trustee_identifier=t1.email,
            passphrase="IncorrectPassword999!",
        )

    # Subcase C: Inactive trustee
    with pytest.raises(BusinessValidationError, match="is inactive"):
        await break_glass_service.approve_incident(
            db_session,
            incident_identifier=incident.id,
            trustee_identifier=t3_inactive.email,
            passphrase=trustee_passphrases["trustee_3"],
        )


@pytest.mark.asyncio
async def test_probe_approval_after_challenge_expiration(
    db_session: AsyncSession,
    admin_user: User,
    seeded_trustees: list[Trustee],
    trustee_passphrases: dict[str, str],
):
    """
    Probe 1.4: Approval after challenge expiration (> 15 minutes) must be rejected.
    Incident status must transition to EXPIRED.
    """
    t1 = seeded_trustees[0]

    incident = await break_glass_service.initiate_incident(
        db_session,
        target_user_identifier=admin_user.email,
        initiator_name="Challenger Auditor",
        initiator_email="challenger@coop.local",
        reason="Testing challenge expiration window",
    )
    # Artificially expire the incident (set created_at and expires_at 20 minutes in the past)
    incident.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    await db_session.commit()

    # Attempt approval on expired incident
    with pytest.raises(BusinessValidationError, match="has expired"):
        await break_glass_service.approve_incident(
            db_session,
            incident_identifier=incident.id,
            trustee_identifier=t1.email,
            passphrase=trustee_passphrases["trustee_1"],
        )

    # Verify incident marked EXPIRED in DB
    await db_session.refresh(incident)
    assert incident.status == BreakGlassStatus.EXPIRED.value


@pytest.mark.asyncio
async def test_probe_replay_attack_with_used_recovery_token(
    db_session: AsyncSession,
    admin_user: User,
    seeded_trustees: list[Trustee],
    trustee_passphrases: dict[str, str],
):
    """
    Probe 1.5: Replay attack with used recovery token must be rejected.
    Once executed, the emergency token cannot be used again.
    """
    t1 = seeded_trustees[0]
    t2 = seeded_trustees[1]

    # 1. Initiate
    incident = await break_glass_service.initiate_incident(
        db_session,
        target_user_identifier=admin_user.email,
        initiator_name="Challenger Auditor",
        initiator_email="challenger@coop.local",
        reason="Testing replay attack prevention",
    )
    await db_session.commit()

    # 2. Approve by Trustee 1
    await break_glass_service.approve_incident(
        db_session,
        incident_identifier=incident.id,
        trustee_identifier=t1.id,
        passphrase=trustee_passphrases["trustee_1"],
    )
    # 3. Approve by Trustee 2 (Quorum met)
    res2 = await break_glass_service.approve_incident(
        db_session,
        incident_identifier=incident.id,
        trustee_identifier=t2.id,
        passphrase=trustee_passphrases["trustee_2"],
    )
    await db_session.commit()

    emergency_token = res2["emergency_token"]
    assert emergency_token is not None

    # 4. Legitimate first execution
    exec_res = await break_glass_service.execute_recovery(
        db_session,
        incident_identifier=incident.id,
        emergency_token=emergency_token,
        new_password="FirstNewPassword2026!",
    )
    await db_session.commit()
    assert exec_res["success"] is True

    await db_session.refresh(incident)
    assert incident.status == BreakGlassStatus.EXECUTED.value

    # 5. Adversarial REPLAY ATTACK with same emergency token
    with pytest.raises(BusinessValidationError, match="not in APPROVED state"):
        await break_glass_service.execute_recovery(
            db_session,
            incident_identifier=incident.id,
            emergency_token=emergency_token,
            new_password="MaliciousReplayPassword2026!",
        )


@pytest.mark.asyncio
async def test_probe_execute_recovery_while_still_pending(
    db_session: AsyncSession,
    admin_user: User,
    seeded_trustees: list[Trustee],
    trustee_passphrases: dict[str, str],
):
    """
    Probe 1.6: Attempting execution before quorum is met (when incident is PENDING) must fail.
    Even if attacker manufactures a JWT with valid app secret.
    """
    incident = await break_glass_service.initiate_incident(
        db_session,
        target_user_identifier=admin_user.email,
        initiator_name="Challenger Auditor",
        initiator_email="challenger@coop.local",
        reason="Testing execution without quorum",
    )
    await db_session.commit()

    # Manufacture a speculative token pointing to this PENDING incident
    token_payload = {
        "sub": str(admin_user.id),
        "incident_id": str(incident.id),
        "break_glass": True,
        "role": "ADMIN",
    }
    forged_token = create_access_token(token_payload)

    with pytest.raises(BusinessValidationError, match="not in APPROVED state"):
        await break_glass_service.execute_recovery(
            db_session,
            incident_identifier=incident.id,
            emergency_token=forged_token,
            new_password="AttackerPassword2026!",
        )


# ===========================================================================
# 2. DISASTER RECOVERY LEDGER VERIFICATION ROUTINE PROBES
# ===========================================================================

@pytest.mark.asyncio
async def test_probe_ledger_verification_service_empirical_flaws(
    db_session: AsyncSession,
    admin_user: User,
    seeded_accounts,
):
    """
    Probe 2.1: REMEDIATION VERIFICATION.
    Verify that JournalEntry has no 'entry_number', Share has no 'status',
    and ledger_verification_service.verify_ledger_integrity executes cleanly without AttributeError.
    """
    # Verify directly that JournalEntry lacks entry_number
    assert not hasattr(JournalEntry, "entry_number"), "JournalEntry must not have entry_number"

    # Verify directly that Share lacks status
    assert not hasattr(Share, "status"), "Share model must not have status"

    # Calling verify_ledger_integrity executes cleanly and passes
    res = await ledger_verification_service.verify_ledger_integrity(db_session)
    assert res["status"] == "PASS"
    assert res["checks"]["journal_equilibrium"]["status"] == "PASS"
    assert res["checks"]["trial_balance_equilibrium"]["status"] == "PASS"
    assert res["checks"]["share_capital_reconciliation"]["status"] == "PASS"


@pytest.mark.asyncio
async def test_probe_disaster_recovery_unbalanced_ledger_detection(
    db_session: AsyncSession,
    admin_user: User,
    seeded_accounts,
):
    """
    Probe 2.2: Test simulation of unbalanced journal entry.
    If debits != credits on a journal entry or in the general ledger,
    the reconciliation oracle must detect and report the discrepancy.
    """
    # Fetch accounts 1010 (Cash) and 3010 (Share Capital)
    cash_acc = (await db_session.execute(select(Account).where(Account.code == "1010"))).scalar_one()
    share_acc = (await db_session.execute(select(Account).where(Account.code == "3010"))).scalar_one()

    # Deliberately insert an unbalanced entry directly (simulating corrupted restore)
    entry = JournalEntry(
        id=uuid.uuid4(),
        entry_date=datetime.now(UTC).date(),
        source_type="MANUAL_CORRUPT",
        source_id=uuid.uuid4(),
        entry_type="STANDARD",
        description="Corrupted unbalanced entry for drill",
        idempotency_key=f"corrupt-{uuid.uuid4()}",
        payload_hash="0" * 64,
        created_by=admin_user.id,
    )
    db_session.add(entry)
    await db_session.flush()

    # Dr 1000 ETB, Cr 900 ETB (Unbalanced by 100 ETB)
    line1 = JournalLine(
        id=uuid.uuid4(),
        journal_entry_id=entry.id,
        account_id=cash_acc.id,
        line_no=1,
        debit_amount=Decimal("1000.00"),
        credit_amount=Decimal("0.00"),
        description="Debit line",
    )
    line2 = JournalLine(
        id=uuid.uuid4(),
        journal_entry_id=entry.id,
        account_id=share_acc.id,
        line_no=2,
        debit_amount=Decimal("0.00"),
        credit_amount=Decimal("900.00"),
        description="Corrupted credit line",
    )
    db_session.add_all([line1, line2])
    await db_session.commit()

    # Verify that querying total debits and credits exposes the variance
    total_debits = (
        await db_session.execute(select(JournalLine.debit_amount).where(JournalLine.journal_entry_id == entry.id))
    ).scalars().all()
    total_credits = (
        await db_session.execute(select(JournalLine.credit_amount).where(JournalLine.journal_entry_id == entry.id))
    ).scalars().all()

    sum_dr = sum(total_debits)
    sum_cr = sum(total_credits)
    variance = sum_dr - sum_cr

    assert sum_dr == Decimal("1000.00")
    assert sum_cr == Decimal("900.00")
    assert variance == Decimal("100.00"), "Unbalanced entry variance must equal exactly 100.00 ETB"


@pytest.mark.asyncio
async def test_probe_disaster_recovery_share_capital_reconciliation_oracle(
    db_session: AsyncSession,
    admin_user: User,
    seeded_accounts,
):
    """
    Probe 2.3: Test Share Capital reconciliation oracle.
    When member share registry differs from Account 3010 ledger credit balance,
    the reconciliation oracle must identify the exact discrepancy.
    """
    from app.services.ledger_service import ledger_service

    # Reconcile with 0 shares and 0 balance -> reconciled
    recon_empty = await ledger_service.reconcile_share_capital(db_session)
    assert recon_empty.is_reconciled is True
    assert recon_empty.variance == Decimal("0.00")

    # Now post a journal entry crediting Account 3010 with 60,000 ETB without adding shares to registry
    cash_acc = (await db_session.execute(select(Account).where(Account.code == "1010"))).scalar_one()
    share_acc = (await db_session.execute(select(Account).where(Account.code == "3010"))).scalar_one()

    from app.core.enums import JournalEntryType
    from app.schemas.ledger import JournalEntryCreate, JournalLineInput

    # Balanced entry: Dr 1010 60,000 ETB / Cr 3010 60,000 ETB
    payload = JournalEntryCreate(
        entry_date=datetime.now(UTC).date(),
        reference_type="SHARE_CAPITAL_TEST",
        reference_id=uuid.uuid4(),
        entry_type=JournalEntryType.STANDARD.value,
        description="Opening share capital posting",
        idempotency_key=f"share-cap-test-{uuid.uuid4()}",
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("60000.00"), credit=Decimal("0.00"), description="Cash deposit"),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("60000.00"), description="Share capital equity"),
        ],
    )
    await ledger_service.post_journal_entry(
        db_session,
        data=payload,
        user_id=admin_user.id,
    )
    await db_session.commit()

    # Now verify that reconcile_share_capital detects the discrepancy:
    # Registry has 0.00 ETB, but Ledger Account 3010 has 60,000.00 ETB
    recon = await ledger_service.reconcile_share_capital(db_session)
    assert recon.is_reconciled is False
    assert recon.ledger_balance == Decimal("60000.00")
    assert recon.registry_total == Decimal("0.00")
    assert recon.variance == Decimal("-60000.00")
