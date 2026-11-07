"""
Double-Entry Ledger Test Suite (Milestone 2).

Covers:
    - Pydantic schema validation (scale-2, finite, non-negative, balanced entries)
    - Double-entry invariants: sum(debits) == sum(credits), len(lines) >= 2
    - Idempotency key replay and conflict detection
    - Symmetrical reversal engine and reversal guards (ADV-M2-10, ADV-M2-11)
    - Trial Balance generation and debit/credit equality
    - Policy quarantine: UBR-3 (ADV-M2-17), UBR-15 (ADV-M2-16)
    - Adversarial scenarios ADV-M2-01 through ADV-M2-09
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessValidationError,
    DuplicateError,
    InvalidStateTransitionError,
)
from app.models.user import User
from app.schemas.ledger import (
    JournalEntryCreate,
    JournalLineInput,
)
from app.services.ledger_service import ledger_service

# =============================================================================
# 1. Schema Validation Tests
# =============================================================================


def test_journal_line_scale_2_and_non_finite_rejection():
    """Verify JournalLineInput rejects non-finite decimals, floats, and scale > 2."""
    acc_id = uuid.uuid4()

    # Reject float
    with pytest.raises(ValueError, match="Float type forbidden"):
        JournalLineInput(account_id=acc_id, debit=100.50, credit=Decimal("0.00"))

    # Reject non-finite strings
    for bad_val in ("NaN", "Infinity", "-Infinity", "nan", "inf"):
        with pytest.raises(ValueError, match="must be finite|Invalid monetary"):
            JournalLineInput(account_id=acc_id, debit=bad_val, credit=Decimal("0.00"))

    # Reject scale > 2 decimal places
    with pytest.raises(ValueError, match="exceeds 2 decimal places"):
        JournalLineInput(account_id=acc_id, debit=Decimal("100.555"), credit=Decimal("0.00"))

    # Reject negative
    with pytest.raises(ValueError, match="cannot be negative"):
        JournalLineInput(account_id=acc_id, debit=Decimal("-10.00"), credit=Decimal("0.00"))


def test_journal_line_simultaneous_debit_credit_rejection():
    """Verify line cannot have both debit > 0 and credit > 0."""
    acc_id = uuid.uuid4()
    with pytest.raises(ValueError, match="cannot have both debit > 0 and credit > 0"):
        JournalLineInput(account_id=acc_id, debit=Decimal("100.00"), credit=Decimal("50.00"))


def test_journal_line_both_zero_rejection():
    """Verify line cannot have both debit == 0 and credit == 0."""
    acc_id = uuid.uuid4()
    with pytest.raises(ValueError, match="must have either debit > 0 or credit > 0"):
        JournalLineInput(account_id=acc_id, debit=Decimal("0.00"), credit=Decimal("0.00"))


def test_journal_entry_unbalanced_rejected():
    """Verify JournalEntryCreate rejects unbalanced entries (sum(debits) != sum(credits))."""
    with pytest.raises(ValueError, match="Unbalanced journal entry"):
        JournalEntryCreate(
            entry_date=date.today(),
            reference_type="GENERAL",
            description="Unbalanced",
            idempotency_key=str(uuid.uuid4()),
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("100.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("99.99")),
            ],
        )


def test_journal_entry_single_line_rejected():
    """Verify JournalEntryCreate rejects entries with < 2 lines."""
    with pytest.raises(ValueError):
        JournalEntryCreate(
            entry_date=date.today(),
            reference_type="GENERAL",
            description="Single line",
            idempotency_key=str(uuid.uuid4()),
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("100.00"), credit=Decimal("0.00")),
            ],
        )


# =============================================================================
# 2. Posting Service Integration Tests
# =============================================================================


@pytest.mark.asyncio
async def test_post_balanced_journal_entry_success(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Verify posting a balanced double-entry journal entry atomically creates header and lines."""
    idem_key = f"test-post-{uuid.uuid4()}"
    entry_data = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        description="Initial capital contribution",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("100000.00"), credit=Decimal("0.00"), description="Debit Bank"),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("100000.00"), description="Credit Member Equity"),
        ],
    )

    entry = await ledger_service.post_journal_entry(
        db_session, entry_data, user_id=admin_user.id
    )
    await db_session.commit()

    assert entry.id is not None
    assert entry.idempotency_key == idem_key
    assert len(entry.lines) == 2
    assert entry.lines[0].debit_amount == Decimal("100000.00")
    assert entry.lines[1].credit_amount == Decimal("100000.00")


@pytest.mark.asyncio
async def test_idempotency_replay_returns_same_entry(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Verify submitting identical payload with same idempotency_key returns existing entry."""
    idem_key = f"idem-replay-{uuid.uuid4()}"
    payload = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        description="Replay test",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("500.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("500.00")),
        ],
    )

    entry1 = await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)
    await db_session.commit()

    # Replay
    entry2 = await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)
    await db_session.commit()

    assert entry1.id == entry2.id


@pytest.mark.asyncio
async def test_idempotency_conflict_different_payload(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Verify reusing idempotency_key with modified payload raises DuplicateError (409)."""
    idem_key = f"idem-conflict-{uuid.uuid4()}"
    payload1 = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        description="First attempt",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("500.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("500.00")),
        ],
    )
    await ledger_service.post_journal_entry(db_session, payload1, user_id=admin_user.id)
    await db_session.commit()

    payload2 = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        description="Tampered attempt with different amount",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("600.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("600.00")),
        ],
    )
    with pytest.raises(DuplicateError, match="differing transaction payload"):
        await ledger_service.post_journal_entry(db_session, payload2, user_id=admin_user.id)


@pytest.mark.asyncio
async def test_symmetrical_reversal(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Verify symmetrical reversal creates inverted journal entry linking to original."""
    idem_key = f"orig-entry-{uuid.uuid4()}"
    entry_data = JournalEntryCreate(
        entry_date=date(2026, 4, 2),
        reference_type="GENERAL",
        description="Entry to be reversed",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("1500.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="5010", debit=Decimal("0.00"), credit=Decimal("1500.00")),
        ],
    )
    original = await ledger_service.post_journal_entry(db_session, entry_data, user_id=admin_user.id)
    await db_session.commit()

    reversal = await ledger_service.reverse_journal_entry(
        db_session,
        original_entry_id=original.id,
        reason="Posting error correction",
        reversed_by=admin_user.id,
    )
    await db_session.commit()

    assert reversal.reversal_of_entry_id == original.id
    assert reversal.entry_type == "REVERSAL"
    assert len(reversal.lines) == 2

    # Verify debits and credits inverted
    line1 = reversal.lines[0]
    line2 = reversal.lines[1]
    assert line1.debit_amount == Decimal("0.00")
    assert line1.credit_amount == Decimal("1500.00")
    assert line2.debit_amount == Decimal("1500.00")
    assert line2.credit_amount == Decimal("0.00")


@pytest.mark.asyncio
async def test_adv_m2_10_duplicate_reversal_rejected(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """ADV-M2-10: Attempting second reversal of an already-reversed entry must fail."""
    entry_data = JournalEntryCreate(
        entry_date=date(2026, 4, 2),
        reference_type="GENERAL",
        description="Single reversal entry",
        idempotency_key=str(uuid.uuid4()),
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("200.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="5010", debit=Decimal("0.00"), credit=Decimal("200.00")),
        ],
    )
    original = await ledger_service.post_journal_entry(db_session, entry_data, user_id=admin_user.id)
    await db_session.commit()

    # First reversal succeeds
    await ledger_service.reverse_journal_entry(
        db_session, original_entry_id=original.id, reason="First reversal", reversed_by=admin_user.id
    )
    await db_session.commit()

    # Second reversal must fail
    with pytest.raises(DuplicateError, match="already been reversed"):
        await ledger_service.reverse_journal_entry(
            db_session, original_entry_id=original.id, reason="Second reversal", reversed_by=admin_user.id
        )


@pytest.mark.asyncio
async def test_adv_m2_11_reversal_of_reversal_rejected(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """ADV-M2-11: Attempting to reverse a reversal entry must fail."""
    entry_data = JournalEntryCreate(
        entry_date=date(2026, 4, 2),
        reference_type="GENERAL",
        description="Entry before reversal",
        idempotency_key=str(uuid.uuid4()),
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("300.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="5010", debit=Decimal("0.00"), credit=Decimal("300.00")),
        ],
    )
    original = await ledger_service.post_journal_entry(db_session, entry_data, user_id=admin_user.id)
    await db_session.commit()

    reversal = await ledger_service.reverse_journal_entry(
        db_session, original_entry_id=original.id, reason="Correction", reversed_by=admin_user.id
    )
    await db_session.commit()

    # Attempting to reverse the reversal entry must fail
    with pytest.raises(InvalidStateTransitionError, match="already a reversal"):
        await ledger_service.reverse_journal_entry(
            db_session, original_entry_id=reversal.id, reason="Reverse the reversal", reversed_by=admin_user.id
        )


@pytest.mark.asyncio
async def test_trial_balance_balanced(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Verify Trial Balance generation asserts sum(debits) == sum(credits)."""
    # Post transaction 1: Capital injection 50,000
    await ledger_service.post_journal_entry(
        db_session,
        JournalEntryCreate(
            entry_date=date(2026, 4, 1),
            reference_type="GENERAL",
            description="Capital injection",
            idempotency_key=str(uuid.uuid4()),
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("50000.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("50000.00")),
            ],
        ),
        user_id=admin_user.id,
    )
    # Post transaction 2: Expense payment 5,000
    await ledger_service.post_journal_entry(
        db_session,
        JournalEntryCreate(
            entry_date=date(2026, 4, 2),
            reference_type="EXPENSE",
            description="Office rent expense",
            idempotency_key=str(uuid.uuid4()),
            lines=[
                JournalLineInput(account_code="5010", debit=Decimal("5000.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="1010", debit=Decimal("0.00"), credit=Decimal("5000.00")),
            ],
        ),
        user_id=admin_user.id,
    )
    await db_session.commit()

    tb = await ledger_service.get_trial_balance(db_session)
    assert tb.is_balanced is True
    assert tb.total_debits == tb.total_credits
    assert tb.total_debits == Decimal("55000.00")


@pytest.mark.asyncio
async def test_bootstrap_coa_idempotency(db_session: AsyncSession, admin_user: User):
    """Verify bootstrap_chart_of_accounts seeds 9 accounts and skips on subsequent runs."""
    res1 = await ledger_service.bootstrap_chart_of_accounts(db_session, admin_user.id)
    await db_session.commit()
    # At least created on first run (or skipped if already seeded)
    assert res1["created"] + res1["skipped"] == 11

    # Second run: strictly 11 skipped, 0 created
    res2 = await ledger_service.bootstrap_chart_of_accounts(db_session, admin_user.id)
    await db_session.commit()
    assert res2["created"] == 0
    assert res2["skipped"] == 11


# =============================================================================
# 3. Policy Quarantine Tests (UBR-3, UBR-15)
# =============================================================================


@pytest.mark.asyncio
async def test_adv_m2_16_ubr15_opening_balance_quarantine(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """ADV-M2-16 / UBR-15: Manual journal entry to 3090 Opening Balance Equity must be rejected."""
    payload = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        entry_type="STANDARD",
        description="Manual opening balance attempt",
        idempotency_key=str(uuid.uuid4()),
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("10000.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3090", debit=Decimal("0.00"), credit=Decimal("10000.00")),
        ],
    )
    with pytest.raises(BusinessValidationError, match="Opening Balance Equity .* approved cut-off batch import"):
        await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)


@pytest.mark.asyncio
async def test_adv_m2_17_ubr3_rental_to_member_quarantine(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """ADV-M2-17 / UBR-3: Crediting member account from rental income must be rejected."""
    fake_member_id = uuid.uuid4()
    payload = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="RENTAL",
        description="Attempt to allocate rental dividend to member",
        idempotency_key=str(uuid.uuid4()),
        lines=[
            JournalLineInput(account_code="4020", debit=Decimal("5000.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="2010", debit=Decimal("0.00"), credit=Decimal("5000.00"), member_id=fake_member_id),
        ],
    )
    with pytest.raises(BusinessValidationError, match="Crediting rental or investment proceeds to individual member accounts"):
        await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)


# =============================================================================
# 4. PostgreSQL Specific Trigger Tests (ADV-M2-02, ADV-M2-07, 08, 09)
# =============================================================================


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_adv_m2_02_pg_unbalanced_entry_deferred_trigger(pg_engine):
    """ADV-M2-02: Direct SQL insert of unbalanced entry must fail commit via trigger."""
    async with pg_engine.begin() as conn:
        # Create an entry
        entry_id = uuid.uuid4()
        user_stmt = await conn.execute(text("SELECT id FROM coop.users WHERE role='ADMIN' LIMIT 1"))
        user_row = user_stmt.fetchone()
        if not user_row:
            pytest.skip("No admin user in postgres test database")
        u_id = user_row[0]

        acc_stmt = await conn.execute(text("SELECT id FROM coop.accounts WHERE code='1010'"))
        acc_1010 = acc_stmt.scalar_one()
        acc_stmt = await conn.execute(text("SELECT id FROM coop.accounts WHERE code='3010'"))
        acc_3010 = acc_stmt.scalar_one()

        await conn.execute(
            text("""
                INSERT INTO coop.journal_entries (id, entry_date, posted_at, source_type, entry_type, description, idempotency_key, payload_hash, created_by)
                VALUES (:id, CURRENT_DATE, NOW(), 'TEST', 'STANDARD', 'Unbalanced SQL entry', :idem, 'hash123', :uid)
            """),
            {"id": entry_id, "idem": str(uuid.uuid4()), "uid": u_id},
        )
        # Insert unbalanced lines: debit 100, credit 90
        await conn.execute(
            text("""
                INSERT INTO coop.journal_entry_lines (id, journal_entry_id, line_no, account_id, debit_amount, credit_amount)
                VALUES (gen_random_uuid(), :entry_id, 1, :acc, 100.00, 0.00)
            """),
            {"entry_id": entry_id, "acc": acc_1010},
        )
        await conn.execute(
            text("""
                INSERT INTO coop.journal_entry_lines (id, journal_entry_id, line_no, account_id, debit_amount, credit_amount)
                VALUES (gen_random_uuid(), :entry_id, 2, :acc, 0.00, 90.00)
            """),
            {"entry_id": entry_id, "acc": acc_3010},
        )

        # Trigger fires at commit: expect exception
        with pytest.raises(Exception, match="is unbalanced|check_violation"):
            # Exiting the block triggers commit
            pass


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_adv_m2_07_08_09_pg_immutability_triggers(pg_engine):
    """ADV-M2-07, 08, 09: Direct UPDATE, DELETE, TRUNCATE on journal_entries must be rejected."""
    async with pg_engine.begin() as conn:
        with pytest.raises(Exception, match="Immutability violation.*cannot be updated or deleted"):
            await conn.execute(text("UPDATE coop.journal_entries SET description = 'tampered'"))

        with pytest.raises(Exception, match="Immutability violation.*cannot be updated or deleted"):
            await conn.execute(text("DELETE FROM coop.journal_entries"))

        with pytest.raises(Exception, match="Immutability violation.*cannot be truncated"):
            await conn.execute(text("TRUNCATE coop.journal_entries"))


# =============================================================================
# 5. Date Filtering and Range Window Tests
# =============================================================================


@pytest.mark.asyncio
async def test_account_balances_as_of_date_filtering_no_future_leak(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Verify transactions dated after as_of_date do not leak into account balances or trial balance."""
    # Post future entry dated 2026-05-01
    await ledger_service.post_journal_entry(
        db_session,
        JournalEntryCreate(
            entry_date=date(2026, 5, 1),
            reference_type="GENERAL",
            description="Future entry",
            idempotency_key=str(uuid.uuid4()),
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("500.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("500.00")),
            ],
        ),
        user_id=admin_user.id,
    )
    await db_session.commit()

    # Query as of 2026-04-01 (before the future entry)
    bals = await ledger_service.get_account_balances(db_session, as_of_date=date(2026, 4, 1))
    acc_map = {b.account_code: b for b in bals}
    assert acc_map["1010"].total_debit == Decimal("0.00"), "Future debit leaked into past as_of_date query"
    assert acc_map["3010"].total_credit == Decimal("0.00"), "Future credit leaked into past as_of_date query"
    assert acc_map["1010"].net_balance == Decimal("0.00")

    # Trial balance must also be zero debits and zero credits
    tb = await ledger_service.get_trial_balance(db_session, as_of_date=date(2026, 4, 1))
    assert tb.is_balanced is True
    assert tb.total_debits == Decimal("0.00")
    assert tb.total_credits == Decimal("0.00")


@pytest.mark.asyncio
async def test_account_balances_date_range_slice(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Verify date window [from_date, to_date] strictly isolates matching transactions."""
    # E1: 2026-01-15 (Past)
    await ledger_service.post_journal_entry(
        db_session,
        JournalEntryCreate(
            entry_date=date(2026, 1, 15),
            reference_type="GENERAL",
            description="E1",
            idempotency_key=str(uuid.uuid4()),
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("1000.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("1000.00")),
            ],
        ),
        user_id=admin_user.id,
    )
    # E2: 2026-02-15 (Target period)
    await ledger_service.post_journal_entry(
        db_session,
        JournalEntryCreate(
            entry_date=date(2026, 2, 15),
            reference_type="EXPENSE",
            description="E2",
            idempotency_key=str(uuid.uuid4()),
            lines=[
                JournalLineInput(account_code="5010", debit=Decimal("200.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="1010", debit=Decimal("0.00"), credit=Decimal("200.00")),
            ],
        ),
        user_id=admin_user.id,
    )
    # E3: 2026-03-15 (Future)
    await ledger_service.post_journal_entry(
        db_session,
        JournalEntryCreate(
            entry_date=date(2026, 3, 15),
            reference_type="GENERAL",
            description="E3",
            idempotency_key=str(uuid.uuid4()),
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("400.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="4010", debit=Decimal("0.00"), credit=Decimal("400.00")),
            ],
        ),
        user_id=admin_user.id,
    )
    await db_session.commit()

    # Query February slice
    bals = await ledger_service.get_account_balances(
        db_session, from_date=date(2026, 2, 1), to_date=date(2026, 2, 28)
    )
    acc_map = {b.account_code: b for b in bals}
    assert acc_map["5010"].total_debit == Decimal("200.00")
    assert acc_map["1010"].total_credit == Decimal("200.00")
    assert acc_map["1010"].total_debit == Decimal("0.00")
    assert acc_map["3010"].total_credit == Decimal("0.00")
    assert acc_map["4010"].total_credit == Decimal("0.00")

    tb = await ledger_service.get_trial_balance(
        db_session, from_date=date(2026, 2, 1), to_date=date(2026, 2, 28)
    )
    assert tb.is_balanced is True
    assert tb.total_debits == Decimal("200.00")
    assert tb.total_credits == Decimal("200.00")


@pytest.mark.asyncio
async def test_trial_balance_empty_date_window_returns_zero_balances(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Verify trial balance on an empty date window returns all accounts with zero totals."""
    tb = await ledger_service.get_trial_balance(
        db_session, from_date=date(2020, 1, 1), to_date=date(2020, 1, 31)
    )
    assert tb.is_balanced is True
    assert tb.total_debits == Decimal("0.00")
    assert tb.total_credits == Decimal("0.00")
    assert len(tb.accounts) >= 9
    for acc in tb.accounts:
        assert acc.total_debit == Decimal("0.00")
        assert acc.total_credit == Decimal("0.00")
        assert acc.net_balance == Decimal("0.00")


# =============================================================================
# 6. Feature 14 Derived Projection Reconciliation Tests
# =============================================================================


@pytest.mark.asyncio
async def test_reconcile_share_capital_detects_unposted_variance(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Feature 14: Reconciling share registry before posting ledger entry must detect positive variance."""
    from app.models.system_config import SystemConfig
    from app.schemas.member import MemberCreate
    from app.services.member_service import member_service

    # Bootstrap config
    for k, v, vt in [
        ("MEMBERSHIP_OPEN", "true", "BOOLEAN"),
        ("SHARE_VALUE", "5000.00", "DECIMAL"),
        ("SHARES_PER_MEMBER", "12", "INTEGER"),
    ]:
        stmt = select(SystemConfig).where(SystemConfig.config_key == k, SystemConfig.effective_to.is_(None))
        existing = (await db_session.execute(stmt)).scalar_one_or_none()
        if existing:
            existing.config_value = v
        else:
            db_session.add(SystemConfig(
                id=uuid.uuid4(),
                config_key=k,
                config_value=v,
                value_type=vt,
                description=k,
                effective_from=date(2020, 1, 1),
                created_by=admin_user.id,
            ))
    await db_session.commit()

    # Create active member with 12 shares @ ETB 5,000 = ETB 60,000
    _ = await member_service.create_member(
        db_session,
        data=MemberCreate(
            member_number=f"MEM-{uuid.uuid4().hex[:6].upper()}",
            full_name="Fatuma Roba",
            phone="+251911998877",
            date_joined=date(2026, 1, 1),
        ),
        user_id=admin_user.id,
    )

    # Run reconciliation: Ledger has 0.00, Share Registry has 60,000.00
    report = await ledger_service.reconcile_share_capital(db_session)
    assert report.total_active_members >= 1
    assert report.registry_total >= Decimal("60000.00")
    assert report.ledger_balance == Decimal("0.00")
    assert report.variance == report.registry_total
    assert report.is_reconciled is False


@pytest.mark.asyncio
async def test_reconcile_share_capital_balanced_happy_path(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Feature 14: When Account 3010 matches share registry, variance must be 0.00 and is_reconciled True."""
    from app.models.system_config import SystemConfig
    from app.schemas.member import MemberCreate
    from app.services.member_service import member_service

    for k, v, vt in [
        ("MEMBERSHIP_OPEN", "true", "BOOLEAN"),
        ("SHARE_VALUE", "5000.00", "DECIMAL"),
        ("SHARES_PER_MEMBER", "12", "INTEGER"),
    ]:
        stmt = select(SystemConfig).where(SystemConfig.config_key == k, SystemConfig.effective_to.is_(None))
        existing = (await db_session.execute(stmt)).scalar_one_or_none()
        if existing:
            existing.config_value = v
        else:
            db_session.add(SystemConfig(
                id=uuid.uuid4(),
                config_key=k,
                config_value=v,
                value_type=vt,
                description=k,
                effective_from=date(2020, 1, 1),
                created_by=admin_user.id,
            ))
    await db_session.commit()

    # Create member
    member = await member_service.create_member(
        db_session,
        data=MemberCreate(
            member_number=f"MEM-{uuid.uuid4().hex[:6].upper()}",
            full_name="Derartu Tulu",
            phone="+251911445566",
            date_joined=date(2026, 2, 1),
        ),
        user_id=admin_user.id,
    )

    # Post balanced capital entry for member: Dr 1010 Bank 60,000, Cr 3010 Share Capital 60,000
    post_payload = JournalEntryCreate(
        entry_date=date(2026, 2, 1),
        reference_type="CAPITAL",
        description="Member initial share capital allotment",
        idempotency_key=str(uuid.uuid4()),
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("60000.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("60000.00"), member_id=member.id),
        ],
    )
    await ledger_service.post_journal_entry(db_session, post_payload, user_id=admin_user.id)

    # Reconcile as of 2026-02-01
    report = await ledger_service.reconcile_share_capital(db_session, as_of_date=date(2026, 2, 1))
    assert report.registry_total == Decimal("60000.00")
    assert report.ledger_balance == Decimal("60000.00")
    assert report.variance == Decimal("0.00")
    assert report.is_reconciled is True
    assert len(report.discrepancies) == 0


@pytest.mark.asyncio
async def test_reconcile_share_capital_sync_prohibited_by_ubr15(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Feature 14 / UBR-15: Automated sync must fail closed to protect share registry immutability."""
    with pytest.raises(BusinessValidationError, match="Automated synchronization of share capital is prohibited"):
        await ledger_service.reconcile_share_capital(db_session, sync=True)


@pytest.mark.asyncio
async def test_reconcile_fund_and_project_fail_closed_in_m2(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Feature 14: Calling fund or project reconciliation in M2 must raise NotImplementedError."""
    with pytest.raises(NotImplementedError, match="Fund projection reconciliation requires 'coop.funds'"):
        await ledger_service.reconcile_fund_balances(db_session)

    with pytest.raises(NotImplementedError, match="Project projection reconciliation requires 'coop.projects'"):
        await ledger_service.reconcile_project_balances(db_session)

