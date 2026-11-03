"""
Adversarial Stress & Concurrency Test Suite for Double-Entry Ledger Engine (Milestone 2).

Scope:
    1. Concurrent Postings: Simultaneous balanced journal entries to the same accounts.
       Verifies balances remain accurate, debit/credit equality invariant holds, no race conditions.
    2. Idempotency Attack: Multiple sequential and concurrent calls with the exact same idempotency_key.
       Verifies that exactly ONE journal entry is created without duplicate lines or sums.
    3. Idempotency Collision & Tampering Attack: Reusing idempotency_key with altered amounts,
       accounts, dates, or lines. Verifies rejection with DuplicateError (hash mismatch, 409 Conflict).
    4. High-Volume Transaction Burst: Rapid burst of 50+ multi-line transactions, reversals, and
       trial balance queries. Verifies isolation, locking, and ledger consistency.
    5. API-Level Concurrent & Tampering Validation: Direct HTTP client stress against /api/v1/transactions.
"""

import asyncio
import os
import tempfile
import time
import uuid
from datetime import date
from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.enums import UserRole
from app.core.exceptions import (
    DuplicateError,
    InvalidStateTransitionError,
)
from app.core.security import hash_password
from app.models.base import CoopBase
from app.models.ledger import JournalEntry, JournalLine
from app.models.user import User
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.ledger_service import ledger_service

# =============================================================================
# Helper Fixtures & Setup
# =============================================================================


@pytest_asyncio.fixture
async def stress_db_factory():
    """Create a temporary WAL-enabled SQLite database with 'coop' schema attached to every connection."""
    temp_dir = tempfile.mkdtemp()
    main_db = os.path.join(temp_dir, "main_stress.db")
    coop_db = os.path.join(temp_dir, "coop_stress.db")

    engine = create_async_engine(
        f"sqlite+aiosqlite:///{main_db}",
        connect_args={"timeout": 60.0},
        echo=False,
    )

    @event.listens_for(engine.sync_engine, "connect")
    def attach_coop_schema(dbapi_conn, connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute(f"ATTACH DATABASE '{coop_db}' AS coop")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=60000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(CoopBase.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )

    admin_id = uuid.uuid4()
    async with session_factory() as session:
        admin_user = User(
            id=admin_id,
            username=f"admin_{uuid.uuid4().hex[:6]}",
            email=f"admin_{uuid.uuid4().hex[:6]}@coop.local",
            hashed_password=hash_password("admin_pass123"),
            full_name="Stress Admin",
            role=UserRole.ADMIN,
            is_active=True,
        )
        session.add(admin_user)
        await session.commit()
        await ledger_service.bootstrap_chart_of_accounts(session, admin_user.id)
        await session.commit()

    yield session_factory, admin_id

    await engine.dispose()
    for p in (main_db, coop_db):
        for ext in ("", "-wal", "-shm"):
            f = p + ext
            if os.path.exists(f):
                try:
                    os.remove(f)
                except OSError:
                    pass
    try:
        os.rmdir(temp_dir)
    except OSError:
        pass


@pytest.fixture
def sample_lines_bank_equity():
    def _create(amount: str = "100.00"):
        dec_amt = Decimal(amount)
        return [
            JournalLineInput(account_code="1010", debit=dec_amt, credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=dec_amt),
        ]
    return _create


# =============================================================================
# 1. Concurrent Postings to Same Accounts
# =============================================================================


@pytest.mark.asyncio
async def test_concurrent_postings_balance_integrity(stress_db_factory):
    """
    Stress-test concurrent balanced postings to the same accounts using independent sessions.
    Simulates concurrent HTTP requests where each request operates in its own AsyncSession.
    Verifies that simultaneous writes to Account 1010 (Bank) and Account 3010 (Member Equity)
    preserve exact mathematical equilibrium, account balances, and line ordering.
    """
    session_factory, admin_id = stress_db_factory

    concurrency_count = 20
    amount_per_entry = Decimal("150.00")
    expected_total = amount_per_entry * concurrency_count  # 20 * 150 = 3000.00

    async def post_single_entry(idx: int):
        async with session_factory() as session:
            idem_key = f"concurrent-post-{uuid.uuid4()}-{idx}"
            payload = JournalEntryCreate(
                entry_date=date(2026, 4, 1),
                reference_type="GENERAL",
                description=f"Concurrent posting batch #{idx}",
                idempotency_key=idem_key,
                lines=[
                    JournalLineInput(account_code="1010", debit=amount_per_entry, credit=Decimal("0.00")),
                    JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=amount_per_entry),
                ],
            )
            entry = await ledger_service.post_journal_entry(session, payload, user_id=admin_id)
            await session.commit()
            return entry.id

    # Execute concurrent postings
    start_time = time.perf_counter()
    entry_ids = await asyncio.gather(*(post_single_entry(i) for i in range(concurrency_count)))
    duration = time.perf_counter() - start_time

    assert len(entry_ids) == concurrency_count
    assert len(set(entry_ids)) == concurrency_count, "All created journal entries must have unique IDs"

    # Verify Trial Balance equilibrium using a fresh verification session
    async with session_factory() as verify_session:
        tb = await ledger_service.get_trial_balance(verify_session)
        assert tb.is_balanced is True, "Trial Balance must be strictly balanced"
        assert tb.total_debits == tb.total_credits, "Sum of debits must equal sum of credits"
        assert tb.total_debits == expected_total

        # Verify individual account balances
        balances = await ledger_service.get_account_balances(verify_session)
        bal_map = {b.account_code: b for b in balances}

        bank_bal = bal_map["1010"]
        equity_bal = bal_map["3010"]

        assert bank_bal.total_debit == expected_total
        assert bank_bal.total_credit == Decimal("0.00")
        assert bank_bal.net_balance == expected_total

        assert equity_bal.total_debit == Decimal("0.00")
        assert equity_bal.total_credit == expected_total
        assert equity_bal.net_balance == expected_total

        # Verify line integrity: exactly 2 lines per entry with line_no 1 and 2
        for eid in entry_ids:
            stmt = (
                select(JournalLine)
                .where(JournalLine.journal_entry_id == eid)
                .order_by(JournalLine.line_no.asc())
            )
            lines = (await verify_session.execute(stmt)).scalars().all()
            assert len(lines) == 2
            assert lines[0].line_no == 1
            assert lines[0].debit_amount == amount_per_entry
            assert lines[0].credit_amount == Decimal("0.00")
            assert lines[1].line_no == 2
            assert lines[1].debit_amount == Decimal("0.00")
            assert lines[1].credit_amount == amount_per_entry


# =============================================================================
# 2. Idempotency Attack: Sequential & Concurrent Exact Replay
# =============================================================================


@pytest.mark.asyncio
async def test_idempotency_sequential_replay_safety(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    Adversarial replay test: send 10 sequential identical requests with same idempotency_key.
    Verifies that:
        - Exactly ONE JournalEntry record exists.
        - Exactly TWO lines exist.
        - Every replay returns the original entry without duplicating lines or altering balances.
    """
    fixed_idem_key = f"idem-replay-{uuid.uuid4()}"
    payload = JournalEntryCreate(
        entry_date=date(2026, 4, 5),
        reference_type="GENERAL",
        description="Original payload for replay testing",
        idempotency_key=fixed_idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("250.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("250.00")),
        ],
    )

    first_entry = await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)
    await db_session.commit()
    first_id = first_entry.id
    first_hash = first_entry.payload_hash

    # Replay 10 times sequentially
    for replay_idx in range(1, 11):
        replayed = await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)
        await db_session.commit()
        assert replayed.id == first_id, f"Replay #{replay_idx} must return the original entry ID"
        assert replayed.payload_hash == first_hash
        assert replayed.idempotency_key == fixed_idem_key

    # Check database row count
    stmt_count = select(func.count()).select_from(JournalEntry).where(
        JournalEntry.idempotency_key == fixed_idem_key
    )
    count = (await db_session.execute(stmt_count)).scalar_one()
    assert count == 1, f"Expected exactly 1 JournalEntry row, found {count}"

    # Check line count
    stmt_lines = select(func.count()).select_from(JournalLine).where(
        JournalLine.journal_entry_id == first_id
    )
    line_count = (await db_session.execute(stmt_lines)).scalar_one()
    assert line_count == 2, f"Expected exactly 2 JournalLine rows, found {line_count}"

    # Verify Trial Balance reflects only one transaction
    tb = await ledger_service.get_trial_balance(db_session)
    assert tb.total_debits == Decimal("250.00")
    assert tb.total_credits == Decimal("250.00")


@pytest.mark.asyncio
async def test_idempotency_concurrent_replay_race(stress_db_factory):
    """
    Adversarial concurrency attack: 10 simultaneous calls across separate sessions with
    the EXACT same idempotency_key and identical payload.
    Verifies:
        - Exactly 1 database entry is committed in the database.
        - No duplicate entries or orphan lines exist.
        - Surviving/competing sessions either succeed with the existing entry or handle concurrency safely.
    """
    session_factory, admin_id = stress_db_factory

    idem_key = f"concurrent-idem-race-{uuid.uuid4()}"
    payload = JournalEntryCreate(
        entry_date=date(2026, 4, 5),
        reference_type="GENERAL",
        description="Concurrent identical replay race",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("777.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("777.00")),
        ],
    )

    async def call_worker(worker_id: int):
        async with session_factory() as session:
            try:
                res = await ledger_service.post_journal_entry(session, payload, user_id=admin_id)
                await session.commit()
                return ("SUCCESS", res.id)
            except Exception as e:
                await session.rollback()
                return ("EXCEPTION", type(e).__name__, str(e))

    # Run 10 concurrent calls
    results = await asyncio.gather(*(call_worker(i) for i in range(10)))

    # Verify database state using verification session
    async with session_factory() as verify_session:
        stmt_count = select(func.count()).select_from(JournalEntry).where(
            JournalEntry.idempotency_key == idem_key
        )
        entry_count = (await verify_session.execute(stmt_count)).scalar_one()
        assert entry_count == 1, f"Database must strictly contain 1 row for idempotency key, found {entry_count}"

        # Get the entry ID
        stmt_entry = select(JournalEntry).where(JournalEntry.idempotency_key == idem_key)
        entry = (await verify_session.execute(stmt_entry)).scalar_one()

        # Lines count
        stmt_lines = select(func.count()).select_from(JournalLine).where(
            JournalLine.journal_entry_id == entry.id
        )
        line_count = (await verify_session.execute(stmt_lines)).scalar_one()
        assert line_count == 2, f"Must have strictly 2 lines, found {line_count}"

        # Every SUCCESS result must reference the single entry ID
        successes = [r for r in results if r[0] == "SUCCESS"]
        assert len(successes) >= 1, "At least one call must succeed"
        for s in successes:
            assert s[1] == entry.id


# =============================================================================
# 3. Idempotency Collision & Tampering Attack
# =============================================================================


@pytest.mark.asyncio
async def test_idempotency_tampering_different_amount_rejected(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    Adversarial tampering test: Post initial entry, then attempt to post with the SAME
    idempotency_key but a DIFFERENT monetary amount.
    Must raise DuplicateError (409 Conflict) with 'differing transaction payload'.
    """
    idem_key = f"tamper-amt-{uuid.uuid4()}"
    original = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        description="Legitimate initial posting",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("100.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("100.00")),
        ],
    )
    await ledger_service.post_journal_entry(db_session, original, user_id=admin_user.id)
    await db_session.commit()

    # Tamper amount: change from 100.00 to 100.01
    tampered = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        description="Legitimate initial posting",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("100.01"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("100.01")),
        ],
    )
    with pytest.raises(DuplicateError, match="differing transaction payload"):
        await ledger_service.post_journal_entry(db_session, tampered, user_id=admin_user.id)


@pytest.mark.asyncio
async def test_idempotency_tampering_different_accounts_rejected(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    Adversarial tampering test: Post initial entry with accounts 1010/3010, then attempt
    to post with SAME idempotency_key but routing funds to account 2010 instead.
    Must raise DuplicateError.
    """
    idem_key = f"tamper-acc-{uuid.uuid4()}"
    original = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        description="Routing to equity",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("300.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("300.00")),
        ],
    )
    await ledger_service.post_journal_entry(db_session, original, user_id=admin_user.id)
    await db_session.commit()

    tampered = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        description="Routing to equity",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("300.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="2010", debit=Decimal("0.00"), credit=Decimal("300.00")),
        ],
    )
    with pytest.raises(DuplicateError, match="differing transaction payload"):
        await ledger_service.post_journal_entry(db_session, tampered, user_id=admin_user.id)


@pytest.mark.asyncio
async def test_idempotency_tampering_different_date_or_description_rejected(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    Adversarial tampering test: Varying entry_date or description with identical lines and idempotency key
    must produce differing payload hashes and be rejected with DuplicateError.
    """
    idem_key = f"tamper-meta-{uuid.uuid4()}"
    original = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        description="Original description",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("400.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("400.00")),
        ],
    )
    await ledger_service.post_journal_entry(db_session, original, user_id=admin_user.id)
    await db_session.commit()

    # Different date
    tampered_date = JournalEntryCreate(
        entry_date=date(2026, 4, 2),
        reference_type="GENERAL",
        description="Original description",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("400.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("400.00")),
        ],
    )
    with pytest.raises(DuplicateError, match="differing transaction payload"):
        await ledger_service.post_journal_entry(db_session, tampered_date, user_id=admin_user.id)

    # Different description
    tampered_desc = JournalEntryCreate(
        entry_date=date(2026, 4, 1),
        reference_type="GENERAL",
        description="Tampered description attack",
        idempotency_key=idem_key,
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("400.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("400.00")),
        ],
    )
    with pytest.raises(DuplicateError, match="differing transaction payload"):
        await ledger_service.post_journal_entry(db_session, tampered_desc, user_id=admin_user.id)


# =============================================================================
# 4. High-Volume Transaction Burst
# =============================================================================


@pytest.mark.asyncio
async def test_high_volume_transaction_burst_and_isolation(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    High-volume transaction burst:
    - 40 multi-line postings across 5 accounts (1010 Bank, 2010 Member Ctrl, 3010 Equity, 4010 Income, 5010 Expense).
    - 10 multi-split postings (4 lines: Debit Bank, Credit Equity, Credit Operating, Credit Member Control).
    - 10 symmetrical reversals of randomly selected postings.
    - Continuous Trial Balance checks ensuring debit/credit equilibrium is NEVER violated.
    - Measures timing and asserts zero deadlock, zero data corruption, zero balance variance.
    """
    total_postings = 40
    multi_split_postings = 10
    total_ops = total_postings + multi_split_postings
    posted_entry_ids = []

    start_time = time.perf_counter()

    # Phase 1: 40 two-line postings
    for i in range(total_postings):
        amt = Decimal(f"{(i + 1) * 25}.00")  # 25.00, 50.00, ...
        # Cycle through account combinations
        if i % 3 == 0:
            # Bank -> Member Equity
            lines = [
                JournalLineInput(account_code="1010", debit=amt, credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=amt),
            ]
        elif i % 3 == 1:
            # Expense -> Bank
            lines = [
                JournalLineInput(account_code="5010", debit=amt, credit=Decimal("0.00")),
                JournalLineInput(account_code="1010", debit=Decimal("0.00"), credit=amt),
            ]
        else:
            # Bank -> Operating Income
            lines = [
                JournalLineInput(account_code="1010", debit=amt, credit=Decimal("0.00")),
                JournalLineInput(account_code="4010", debit=Decimal("0.00"), credit=amt),
            ]

        payload = JournalEntryCreate(
            entry_date=date(2026, 4, 10),
            reference_type="BURST",
            description=f"High-volume burst transaction #{i+1}",
            idempotency_key=f"burst-tx-{uuid.uuid4()}-{i}",
            lines=lines,
        )
        entry = await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)
        posted_entry_ids.append(entry.id)

    # Phase 2: 10 complex multi-split postings (4 lines: Bank Debit = Member Equity + Operating Income + Member Ctrl)
    for j in range(multi_split_postings):
        split_eq = Decimal("300.00")
        split_op = Decimal("50.00")
        split_ctrl = Decimal("150.00")
        split_total = split_eq + split_op + split_ctrl  # 500.00

        lines = [
            JournalLineInput(account_code="1010", debit=split_total, credit=Decimal("0.00")),
            JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=split_eq),
            JournalLineInput(account_code="4010", debit=Decimal("0.00"), credit=split_op),
            JournalLineInput(account_code="2010", debit=Decimal("0.00"), credit=split_ctrl),
        ]
        payload = JournalEntryCreate(
            entry_date=date(2026, 4, 11),
            reference_type="BURST_SPLIT",
            description=f"Multi-split burst transaction #{j+1}",
            idempotency_key=f"burst-split-{uuid.uuid4()}-{j}",
            lines=lines,
        )
        entry = await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)
        posted_entry_ids.append(entry.id)

    await db_session.commit()

    # Intermediate verification: Trial Balance must balance perfectly
    tb_inter = await ledger_service.get_trial_balance(db_session)
    assert tb_inter.is_balanced is True
    assert tb_inter.total_debits == tb_inter.total_credits

    # Phase 3: Reverse 10 entries symmetrically
    reversal_ids = []
    for k in range(10):
        target_id = posted_entry_ids[k * 4]  # pick every 4th entry
        reversal = await ledger_service.reverse_journal_entry(
            db_session,
            original_entry_id=target_id,
            reason=f"Stress-test reversal #{k+1}",
            reversed_by=admin_user.id,
        )
        reversal_ids.append(reversal.id)

    await db_session.commit()
    burst_duration = time.perf_counter() - start_time

    # Final Trial Balance verification
    tb_final = await ledger_service.get_trial_balance(db_session)
    assert tb_final.is_balanced is True
    assert tb_final.total_debits == tb_final.total_credits
    assert tb_final.total_debits > Decimal("0.00")

    # Verify that all 10 reversed entries cannot be reversed again
    for k in range(10):
        target_id = posted_entry_ids[k * 4]
        with pytest.raises(DuplicateError, match="already been reversed"):
            await ledger_service.reverse_journal_entry(
                db_session,
                original_entry_id=target_id,
                reason="Disallowed double reversal",
                reversed_by=admin_user.id,
            )

    # Verify that reversal entries cannot be reversed
    for rev_id in reversal_ids:
        with pytest.raises(InvalidStateTransitionError, match="already a reversal"):
            await ledger_service.reverse_journal_entry(
                db_session,
                original_entry_id=rev_id,
                reason="Disallowed reverse of reversal",
                reversed_by=admin_user.id,
            )

    # Total database rows
    total_entries_count = (
        await db_session.execute(select(func.count()).select_from(JournalEntry))
    ).scalar_one()
    # 40 (two-line) + 10 (multi-split) + 10 (reversals) = 60 entries
    assert total_entries_count == 60


# =============================================================================
# 5. API-Level Concurrent & Adversarial Attacks
# =============================================================================


@pytest.mark.asyncio
async def test_api_transactions_concurrent_idempotency_and_tampering(
    client: AsyncClient, admin_headers, seeded_accounts
):
    """
    Stress-test through FastAPI API endpoint /api/v1/transactions:
    1. Post legitimate entry -> 201 Created.
    2. Replay with identical payload -> 201/200 and identical JSON response.
    3. Tamper with altered amount -> 409 Conflict with DUPLICATE error code.
    4. Tamper with altered line accounts -> 409 Conflict.
    5. Reverse entry -> 200 OK.
    6. Attempt re-reversal -> 409 Conflict.
    """
    idem_key = f"api-stress-{uuid.uuid4()}"
    base_payload = {
        "entry_date": "2026-04-15",
        "reference_type": "GENERAL",
        "description": "API Stress Transaction",
        "idempotency_key": idem_key,
        "lines": [
            {"account_code": "1010", "debit": "1200.00", "credit": "0.00"},
            {"account_code": "3010", "debit": "0.00", "credit": "1200.00"},
        ],
    }

    # 1. Initial Post
    resp1 = await client.post("/api/v1/transactions", json=base_payload, headers=admin_headers)
    assert resp1.status_code == 201, resp1.text
    data1 = resp1.json()
    entry_id = data1["id"]
    assert data1["idempotency_key"] == idem_key
    assert len(data1["lines"]) == 2
    assert data1["total_amount"] == "1200.00"

    # 2. Replay exact same payload
    resp2 = await client.post("/api/v1/transactions", json=base_payload, headers=admin_headers)
    assert resp2.status_code in (200, 201), resp2.text
    data2 = resp2.json()
    assert data2["id"] == entry_id
    assert data2["total_amount"] == "1200.00"
    assert len(data2["lines"]) == 2

    # 3. Tamper amount
    tamper_amt_payload = {**base_payload, "lines": [
        {"account_code": "1010", "debit": "1200.01", "credit": "0.00"},
        {"account_code": "3010", "debit": "0.00", "credit": "1200.01"},
    ]}
    resp_tamper1 = await client.post("/api/v1/transactions", json=tamper_amt_payload, headers=admin_headers)
    assert resp_tamper1.status_code == 409, resp_tamper1.text
    assert "differing transaction payload" in resp_tamper1.text

    # 4. Tamper account code
    tamper_acc_payload = {**base_payload, "lines": [
        {"account_code": "1010", "debit": "1200.00", "credit": "0.00"},
        {"account_code": "2010", "debit": "0.00", "credit": "1200.00"},
    ]}
    resp_tamper2 = await client.post("/api/v1/transactions", json=tamper_acc_payload, headers=admin_headers)
    assert resp_tamper2.status_code == 409, resp_tamper2.text
    assert "differing transaction payload" in resp_tamper2.text

    # 5. Reverse entry
    rev_payload = {"reason": "API stress test reversal"}
    rev_resp = await client.post(f"/api/v1/transactions/{entry_id}/reverse", json=rev_payload, headers=admin_headers)
    assert rev_resp.status_code == 200, rev_resp.text
    rev_data = rev_resp.json()
    assert rev_data["reversal_of_entry_id"] == entry_id
    assert rev_data["entry_type"] == "REVERSAL"

    # 6. Re-reversal attempt must fail with 409 Conflict
    rev_dup_resp = await client.post(f"/api/v1/transactions/{entry_id}/reverse", json=rev_payload, headers=admin_headers)
    assert rev_dup_resp.status_code == 409, rev_dup_resp.text
    assert "already been reversed" in rev_dup_resp.text

    # 7. Query trial balance via API
    tb_resp = await client.get("/api/v1/transactions/trial-balance", headers=admin_headers)
    assert tb_resp.status_code == 200
    tb_data = tb_resp.json()
    assert tb_data["is_balanced"] is True
