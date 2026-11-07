"""
Unit and Integration Tests for Ledger Verification Service.

Verifies:
  1. Header-line equilibrium on balanced ledgers.
  2. Detection of unbalanced journal entries (debits != credits).
  3. Detection of corrupted 0-line journal entries (outerjoin verification).
  4. Detection of invalid 1-line journal entries.
  5. Trial balance debit/credit equilibrium check.
  6. Share capital reconciliation against active members and Account 3010.
  7. Cryptographic audit trail integrity verification.
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import JournalEntryType, MemberStatus
from app.models.ledger import Account, JournalEntry, JournalLine
from app.models.member import Member
from app.models.share import Share
from app.models.user import User
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.ledger_service import ledger_service
from app.services.ledger_verification_service import ledger_verification_service


@pytest.mark.asyncio
async def test_ledger_verification_balanced_ledger_passes(
    db_session: AsyncSession,
    admin_user: User,
    seeded_accounts,
):
    """
    Check 1 & Check 2: Verify that a balanced ledger with standard entries passes
    all integrity checks.
    """
    # Post a balanced transaction
    payload = JournalEntryCreate(
        entry_date=date.today(),
        reference_type="TEST_BALANCED",
        reference_id=uuid.uuid4(),
        entry_type=JournalEntryType.STANDARD.value,
        description="Standard balanced entry",
        idempotency_key=f"balanced-test-{uuid.uuid4()}",
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("500.00"), credit=Decimal("0.00"), description="Dr Bank"),
            JournalLineInput(account_code="2010", debit=Decimal("0.00"), credit=Decimal("500.00"), description="Cr Payable"),
        ],
    )
    await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)
    await db_session.commit()

    res = await ledger_verification_service.verify_ledger_integrity(db_session)

    assert res["status"] == "PASS"
    assert res["errors"] == []
    assert res["checks"]["journal_equilibrium"]["status"] == "PASS"
    assert res["checks"]["journal_equilibrium"]["unbalanced_count"] == 0
    assert res["checks"]["trial_balance_equilibrium"]["status"] == "PASS"
    assert res["checks"]["trial_balance_equilibrium"]["variance"] == "0.00"
    assert res["checks"]["share_capital_reconciliation"]["status"] == "PASS"
    assert res["checks"]["audit_trail_integrity"]["status"] == "PASS"


@pytest.mark.asyncio
async def test_ledger_verification_detects_unbalanced_entries(
    db_session: AsyncSession,
    admin_user: User,
    seeded_accounts,
):
    """
    Check 1 & 2: Deliberately bypass ledger service validation to insert an unbalanced
    journal entry directly into the database. LedgerVerificationService must detect it.
    """
    cash_acc = (await db_session.execute(select(Account).where(Account.code == "1010"))).scalar_one()
    payable_acc = (await db_session.execute(select(Account).where(Account.code == "2010"))).scalar_one()

    unbalanced_entry = JournalEntry(
        id=uuid.uuid4(),
        entry_date=date.today(),
        source_type="MANUAL_CORRUPT",
        source_id=uuid.uuid4(),
        entry_type="STANDARD",
        description="Deliberate unbalanced entry for drill",
        idempotency_key=f"unbalanced-{uuid.uuid4()}",
        payload_hash="0" * 64,
        created_by=admin_user.id,
    )
    db_session.add(unbalanced_entry)
    await db_session.flush()

    line1 = JournalLine(
        id=uuid.uuid4(),
        journal_entry_id=unbalanced_entry.id,
        account_id=cash_acc.id,
        line_no=1,
        debit_amount=Decimal("1000.00"),
        credit_amount=Decimal("0.00"),
        description="Debit 1000",
    )
    line2 = JournalLine(
        id=uuid.uuid4(),
        journal_entry_id=unbalanced_entry.id,
        account_id=payable_acc.id,
        line_no=2,
        debit_amount=Decimal("0.00"),
        credit_amount=Decimal("850.00"),  # 150 ETB deficit
        description="Credit 850",
    )
    db_session.add_all([line1, line2])
    await db_session.commit()

    res = await ledger_verification_service.verify_ledger_integrity(db_session)

    assert res["status"] == "FAIL"
    assert res["checks"]["journal_equilibrium"]["status"] == "FAIL"
    assert res["checks"]["journal_equilibrium"]["unbalanced_count"] >= 1
    assert str(unbalanced_entry.id) in res["checks"]["journal_equilibrium"]["entries"]
    assert res["checks"]["trial_balance_equilibrium"]["status"] == "FAIL"
    assert res["checks"]["trial_balance_equilibrium"]["variance"] == "150.00"
    assert any("Unbalanced entry" in err for err in res["errors"])


@pytest.mark.asyncio
async def test_ledger_verification_detects_zero_line_entry(
    db_session: AsyncSession,
    admin_user: User,
    seeded_accounts,
):
    """
    Check 1: An orphaned or corrupt JournalEntry with 0 lines must be caught
    by the outerjoin in unbalanced_query.
    """
    empty_entry = JournalEntry(
        id=uuid.uuid4(),
        entry_date=date.today(),
        source_type="CORRUPT_ZERO_LINES",
        source_id=uuid.uuid4(),
        entry_type="STANDARD",
        description="Corrupted 0-line entry",
        idempotency_key=f"zero-line-{uuid.uuid4()}",
        payload_hash="0" * 64,
        created_by=admin_user.id,
    )
    db_session.add(empty_entry)
    await db_session.commit()

    res = await ledger_verification_service.verify_ledger_integrity(db_session)

    assert res["status"] == "FAIL"
    assert res["checks"]["journal_equilibrium"]["status"] == "FAIL"
    assert res["checks"]["journal_equilibrium"]["unbalanced_count"] >= 1
    assert str(empty_entry.id) in res["checks"]["journal_equilibrium"]["entries"]
    assert any("lines=0" in err for err in res["errors"])


@pytest.mark.asyncio
async def test_ledger_verification_detects_single_line_entry(
    db_session: AsyncSession,
    admin_user: User,
    seeded_accounts,
):
    """
    Check 1: An entry with only 1 line violates double-entry rules (minimum 2 lines required).
    """
    cash_acc = (await db_session.execute(select(Account).where(Account.code == "1010"))).scalar_one()

    single_line_entry = JournalEntry(
        id=uuid.uuid4(),
        entry_date=date.today(),
        source_type="CORRUPT_ONE_LINE",
        source_id=uuid.uuid4(),
        entry_type="STANDARD",
        description="Single line entry",
        idempotency_key=f"single-line-{uuid.uuid4()}",
        payload_hash="0" * 64,
        created_by=admin_user.id,
    )
    db_session.add(single_line_entry)
    await db_session.flush()

    line1 = JournalLine(
        id=uuid.uuid4(),
        journal_entry_id=single_line_entry.id,
        account_id=cash_acc.id,
        line_no=1,
        debit_amount=Decimal("500.00"),
        credit_amount=Decimal("0.00"),
        description="Lone debit",
    )
    db_session.add(line1)
    await db_session.commit()

    res = await ledger_verification_service.verify_ledger_integrity(db_session)

    assert res["status"] == "FAIL"
    assert res["checks"]["journal_equilibrium"]["status"] == "FAIL"
    assert str(single_line_entry.id) in res["checks"]["journal_equilibrium"]["entries"]


@pytest.mark.asyncio
async def test_ledger_verification_detects_share_capital_discrepancy(
    db_session: AsyncSession,
    admin_user: User,
    seeded_accounts,
):
    """
    Check 3: Detect discrepancy when Account 3010 is posted to without corresponding
    member shares in coop.shares registry.
    """
    payload = JournalEntryCreate(
        entry_date=date.today(),
        reference_type="SHARE_CAPITAL_TEST",
        reference_id=uuid.uuid4(),
        entry_type=JournalEntryType.STANDARD.value,
        description="Discrepant share capital posting",
        idempotency_key=f"share-disc-{uuid.uuid4()}",
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("60000.00"), credit=Decimal("0.00"), description="Cash deposit"),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("60000.00"), description="Share capital equity"),
        ],
    )
    await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)
    await db_session.commit()

    res = await ledger_verification_service.verify_ledger_integrity(db_session)

    assert res["status"] == "FAIL"
    assert res["checks"]["share_capital_reconciliation"]["status"] == "FAIL"
    assert res["checks"]["share_capital_reconciliation"]["registry_shares"] == "0.00"
    assert res["checks"]["share_capital_reconciliation"]["ledger_account_3010"] == "60000.00"
    assert res["checks"]["share_capital_reconciliation"]["variance"] == "-60000.00"


@pytest.mark.asyncio
async def test_ledger_verification_reconciles_active_member_shares(
    db_session: AsyncSession,
    admin_user: User,
    seeded_accounts,
):
    """
    Check 3: When active member has registered shares and Account 3010 matches,
    share capital reconciliation passes.
    """
    member = Member(
        id=uuid.uuid4(),
        member_number="MOM-2026-VERIFY-01",
        full_name="W/ro Martha Legesse",
        phone="+251911998877",
        status=MemberStatus.ACTIVE,
        date_joined=date.today(),
        created_by=admin_user.id,
    )
    db_session.add(member)
    await db_session.flush()

    # Add 12 shares @ 5,000 ETB = 60,000 ETB
    share = Share(
        id=uuid.uuid4(),
        member_id=member.id,
        share_count=12,
        value_per_share=Decimal("5000.00"),
        total_value=Decimal("60000.00"),
        effective_date=date.today(),
        created_by=admin_user.id,
    )
    db_session.add(share)

    # Post matching journal entry crediting 3010 for 60,000 ETB
    payload = JournalEntryCreate(
        entry_date=date.today(),
        reference_type="SHARE_CAPITAL_MATCH",
        reference_id=member.id,
        entry_type=JournalEntryType.STANDARD.value,
        description="Member opening share capital",
        idempotency_key=f"share-match-{uuid.uuid4()}",
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("60000.00"), credit=Decimal("0.00"), description="Deposit"),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("60000.00"), description="Share Capital Equity"),
        ],
    )
    await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)
    await db_session.commit()

    res = await ledger_verification_service.verify_ledger_integrity(db_session)

    assert res["checks"]["share_capital_reconciliation"]["status"] == "PASS"
    assert res["checks"]["share_capital_reconciliation"]["registry_shares"] == "60000.00"
    assert res["checks"]["share_capital_reconciliation"]["ledger_account_3010"] == "60000.00"
    assert res["checks"]["share_capital_reconciliation"]["variance"] == "0.00"
