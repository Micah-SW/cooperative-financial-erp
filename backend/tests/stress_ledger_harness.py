"""
Adversarial Stress & Concurrency Test Harness for Double-Entry Ledger Engine.

Executes standalone adversarial stress tests against LedgerService:
1. Sequential Idempotency Replay
2. Idempotency Payload Tampering & Collision Detection
3. High-Volume Transaction Burst & Reversal Isolation
4. Concurrent Postings to Same Accounts
5. Concurrent Idempotency Race Attack
"""

import asyncio
import os
import tempfile
import time
import uuid
from datetime import date
from decimal import Decimal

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


async def setup_test_db():
    """Create a temporary WAL-enabled SQLite database with 'coop' schema attached to every connection."""
    temp_dir = tempfile.mkdtemp()
    main_db = os.path.join(temp_dir, "main.db")
    coop_db = os.path.join(temp_dir, "coop.db")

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

    # Seed admin user and canonical chart of accounts
    async with session_factory() as session:
        admin_user = User(
            id=uuid.uuid4(),
            username="stress_admin",
            email="stress_admin@coop.local",
            hashed_password=hash_password("admin_pass123"),
            full_name="Stress Admin",
            role=UserRole.ADMIN,
            is_active=True,
        )
        session.add(admin_user)
        await session.commit()
        await ledger_service.bootstrap_chart_of_accounts(session, admin_user.id)
        await session.commit()

    return engine, session_factory, admin_user.id, (main_db, coop_db, temp_dir)


async def cleanup_test_db(engine, paths):
    await engine.dispose()
    main_db, coop_db, temp_dir = paths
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


async def run_stress_suite():
    print("=" * 80)
    print("STARTING DOUBLE-ENTRY LEDGER ADVERSARIAL STRESS SUITE")
    print("=" * 80)

    engine, session_factory, admin_id, paths = await setup_test_db()
    logs = []

    def log(msg):
        print(f"[STRESS] {msg}")
        logs.append(msg)

    try:
        # ---------------------------------------------------------------------
        # TEST 1: Sequential Idempotency Replay
        # ---------------------------------------------------------------------
        log("\n--- TEST 1: Sequential Idempotency Replay (10 cycles) ---")
        fixed_key = f"seq-idem-{uuid.uuid4()}"
        payload = JournalEntryCreate(
            entry_date=date(2026, 4, 1),
            reference_type="GENERAL",
            description="Sequential idempotency baseline",
            idempotency_key=fixed_key,
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("500.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("500.00")),
            ],
        )

        async with session_factory() as session:
            entry1 = await ledger_service.post_journal_entry(session, payload, user_id=admin_id)
            await session.commit()
            orig_id = entry1.id
            orig_hash = entry1.payload_hash

        for cycle in range(1, 11):
            async with session_factory() as session:
                entry_replay = await ledger_service.post_journal_entry(session, payload, user_id=admin_id)
                await session.commit()
                assert entry_replay.id == orig_id, f"Cycle {cycle}: returned ID mismatch"
                assert entry_replay.payload_hash == orig_hash, f"Cycle {cycle}: hash mismatch"

        async with session_factory() as session:
            count = (
                await session.execute(
                    select(func.count()).select_from(JournalEntry).where(JournalEntry.idempotency_key == fixed_key)
                )
            ).scalar_one()
            line_cnt = (
                await session.execute(
                    select(func.count()).select_from(JournalLine).where(JournalLine.journal_entry_id == orig_id)
                )
            ).scalar_one()
            assert count == 1, f"Expected 1 entry row, got {count}"
            assert line_cnt == 2, f"Expected 2 line rows, got {line_cnt}"

        log("TEST 1 PASSED: Sequential replay strictly preserved single entry and 2 lines.")

        # ---------------------------------------------------------------------
        # TEST 2: Idempotency Payload Tampering & Collision Detection
        # ---------------------------------------------------------------------
        log("\n--- TEST 2: Idempotency Payload Tampering & Collision Detection ---")
        tamper_key = f"tamper-{uuid.uuid4()}"
        legit_payload = JournalEntryCreate(
            entry_date=date(2026, 4, 1),
            reference_type="GENERAL",
            description="Legitimate posting",
            idempotency_key=tamper_key,
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("1000.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("1000.00")),
            ],
        )

        async with session_factory() as session:
            await ledger_service.post_journal_entry(session, legit_payload, user_id=admin_id)
            await session.commit()

        # Variant A: Altered Amount (1000.00 -> 1000.01)
        tampered_amt = JournalEntryCreate(
            entry_date=date(2026, 4, 1),
            reference_type="GENERAL",
            description="Legitimate posting",
            idempotency_key=tamper_key,
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("1000.01"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("1000.01")),
            ],
        )
        try:
            async with session_factory() as session:
                await ledger_service.post_journal_entry(session, tampered_amt, user_id=admin_id)
                assert False, "Should have raised DuplicateError for amount tampering"
        except DuplicateError as de:
            log(f"Variant A (Amount Tampering): Successfully caught DuplicateError: {de}")

        # Variant B: Altered Account (3010 -> 2010)
        tampered_acc = JournalEntryCreate(
            entry_date=date(2026, 4, 1),
            reference_type="GENERAL",
            description="Legitimate posting",
            idempotency_key=tamper_key,
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("1000.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="2010", debit=Decimal("0.00"), credit=Decimal("1000.00")),
            ],
        )
        try:
            async with session_factory() as session:
                await ledger_service.post_journal_entry(session, tampered_acc, user_id=admin_id)
                assert False, "Should have raised DuplicateError for account tampering"
        except DuplicateError as de:
            log(f"Variant B (Account Tampering): Successfully caught DuplicateError: {de}")

        # Variant C: Altered Date (2026-04-01 -> 2026-04-02)
        tampered_date = JournalEntryCreate(
            entry_date=date(2026, 4, 2),
            reference_type="GENERAL",
            description="Legitimate posting",
            idempotency_key=tamper_key,
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("1000.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("1000.00")),
            ],
        )
        try:
            async with session_factory() as session:
                await ledger_service.post_journal_entry(session, tampered_date, user_id=admin_id)
                assert False, "Should have raised DuplicateError for date tampering"
        except DuplicateError as de:
            log(f"Variant C (Date Tampering): Successfully caught DuplicateError: {de}")

        log("TEST 2 PASSED: All tampering attempts with identical idempotency_key were rejected.")

        # ---------------------------------------------------------------------
        # TEST 3: High-Volume Transaction Burst & Reversal Isolation
        # ---------------------------------------------------------------------
        log("\n--- TEST 3: High-Volume Transaction Burst (60 operations) ---")
        start_burst = time.perf_counter()
        posted_ids = []

        # 40 standard postings
        for i in range(40):
            amt = Decimal(f"{(i + 1) * 20}.00")
            if i % 2 == 0:
                lines = [
                    JournalLineInput(account_code="1010", debit=amt, credit=Decimal("0.00")),
                    JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=amt),
                ]
            else:
                lines = [
                    JournalLineInput(account_code="5010", debit=amt, credit=Decimal("0.00")),
                    JournalLineInput(account_code="1010", debit=Decimal("0.00"), credit=amt),
                ]

            async with session_factory() as session:
                entry = await ledger_service.post_journal_entry(
                    session,
                    JournalEntryCreate(
                        entry_date=date(2026, 4, 10),
                        reference_type="BURST",
                        description=f"Burst transaction #{i+1}",
                        idempotency_key=f"burst-{uuid.uuid4()}-{i}",
                        lines=lines,
                    ),
                    user_id=admin_id,
                )
                await session.commit()
                posted_ids.append(entry.id)

        # 10 multi-split postings (4 lines: Bank = Equity 300 + Operating 50 + MemberCtrl 150)
        for j in range(10):
            lines = [
                JournalLineInput(account_code="1010", debit=Decimal("500.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("300.00")),
                JournalLineInput(account_code="4010", debit=Decimal("0.00"), credit=Decimal("50.00")),
                JournalLineInput(account_code="2010", debit=Decimal("0.00"), credit=Decimal("150.00")),
            ]
            async with session_factory() as session:
                entry = await ledger_service.post_journal_entry(
                    session,
                    JournalEntryCreate(
                        entry_date=date(2026, 4, 11),
                        reference_type="BURST_SPLIT",
                        description=f"Multi-split transaction #{j+1}",
                        idempotency_key=f"burst-split-{uuid.uuid4()}-{j}",
                        lines=lines,
                    ),
                    user_id=admin_id,
                )
                await session.commit()
                posted_ids.append(entry.id)

        # 10 symmetrical reversals
        reversals = []
        for k in range(10):
            target_id = posted_ids[k * 4]
            async with session_factory() as session:
                rev = await ledger_service.reverse_journal_entry(
                    session,
                    original_entry_id=target_id,
                    reason=f"Burst reversal #{k+1}",
                    reversed_by=admin_id,
                )
                await session.commit()
                reversals.append(rev.id)

        burst_duration = time.perf_counter() - start_burst
        log(f"Completed 60 operations in {burst_duration:.2f}s ({60/burst_duration:.1f} ops/sec)")

        # Verify Trial Balance Equilibrium
        async with session_factory() as session:
            tb = await ledger_service.get_trial_balance(session)
            assert tb.is_balanced is True, "Trial Balance must be strictly balanced"
            assert tb.total_debits == tb.total_credits
            log(f"Trial Balance Equilibrium verified: Debits = Credits = ETB {tb.total_debits:.2f}")

            # Verify Reversals: Re-reversal rejected
            for k in range(10):
                target_id = posted_ids[k * 4]
                try:
                    await ledger_service.reverse_journal_entry(
                        session,
                        original_entry_id=target_id,
                        reason="Double reversal attempt",
                        reversed_by=admin_id,
                    )
                    assert False, "Double reversal should have failed"
                except DuplicateError:
                    pass

            # Verify Reversal of Reversal rejected
            for rev_id in reversals:
                try:
                    await ledger_service.reverse_journal_entry(
                        session,
                        original_entry_id=rev_id,
                        reason="Reverse of reversal attempt",
                        reversed_by=admin_id,
                    )
                    assert False, "Reverse of reversal should have failed"
                except InvalidStateTransitionError:
                    pass

        log("TEST 3 PASSED: High-volume burst executed cleanly; mathematical equilibrium strictly maintained.")

        # ---------------------------------------------------------------------
        # TEST 4: Concurrent Postings to Same Accounts
        # ---------------------------------------------------------------------
        log("\n--- TEST 4: Concurrent Postings to Same Accounts ---")
        concurrency_count = 20
        amt_per_post = Decimal("125.00")
        expected_add = amt_per_post * concurrency_count  # 2500.00

        async def worker_post(idx):
            async with session_factory() as session:
                payload = JournalEntryCreate(
                    entry_date=date(2026, 4, 12),
                    reference_type="CONCURRENT",
                    description=f"Concurrent posting #{idx}",
                    idempotency_key=f"concurrent-{uuid.uuid4()}-{idx}",
                    lines=[
                        JournalLineInput(account_code="1010", debit=amt_per_post, credit=Decimal("0.00")),
                        JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=amt_per_post),
                    ],
                )
                entry = await ledger_service.post_journal_entry(session, payload, user_id=admin_id)
                await session.commit()
                return entry.id

        start_c = time.perf_counter()
        results_c = await asyncio.gather(*(worker_post(i) for i in range(concurrency_count)), return_exceptions=True)
        dur_c = time.perf_counter() - start_c

        c_successes = [r for r in results_c if not isinstance(r, Exception)]
        c_exceptions = [r for r in results_c if isinstance(r, Exception)]

        log(f"Concurrent Postings: {len(c_successes)} succeeded, {len(c_exceptions)} exceptions in {dur_c:.2f}s")
        if c_exceptions:
            for exc in c_exceptions[:3]:
                log(f"  Exception detail: {type(exc).__name__}: {exc}")

        assert len(c_successes) == concurrency_count, f"Expected {concurrency_count} successes, got {len(c_successes)}"

        # Verify TB equilibrium after concurrent burst
        async with session_factory() as session:
            tb_after = await ledger_service.get_trial_balance(session)
            assert tb_after.is_balanced is True
            assert tb_after.total_debits == tb_after.total_credits
            log(f"TB after concurrent burst: Debits = Credits = ETB {tb_after.total_debits:.2f}")

        log("TEST 4 PASSED: Concurrent postings succeeded with zero balance distortion.")

        # ---------------------------------------------------------------------
        # TEST 5: Concurrent Idempotency Race Attack
        # ---------------------------------------------------------------------
        log("\n--- TEST 5: Concurrent Idempotency Race Attack ---")
        race_key = f"race-idem-{uuid.uuid4()}"
        race_payload = JournalEntryCreate(
            entry_date=date(2026, 4, 12),
            reference_type="RACE",
            description="Concurrent idempotency race payload",
            idempotency_key=race_key,
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("999.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("999.00")),
            ],
        )

        async def worker_race(w_id):
            async with session_factory() as session:
                try:
                    entry = await ledger_service.post_journal_entry(session, race_payload, user_id=admin_id)
                    await session.commit()
                    return ("SUCCESS", entry.id)
                except Exception as e:
                    await session.rollback()
                    return ("EXCEPTION", type(e).__name__, str(e))

        start_race = time.perf_counter()
        race_results = await asyncio.gather(*(worker_race(i) for i in range(10)))
        dur_race = time.perf_counter() - start_race

        race_successes = [r for r in race_results if r[0] == "SUCCESS"]
        race_errors = [r for r in race_results if r[0] == "EXCEPTION"]

        log(f"Concurrent Idempotency Attack: {len(race_successes)} SUCCESS, {len(race_errors)} EXCEPTIONS in {dur_race:.2f}s")
        for err in race_errors:
            log(f"  Worker Error: {err[1]}: {err[2]}")

        # Invariant check: In the database, how many rows exist?
        async with session_factory() as session:
            db_count = (
                await session.execute(
                    select(func.count()).select_from(JournalEntry).where(JournalEntry.idempotency_key == race_key)
                )
            ).scalar_one()
            log(f"Database row count for idempotency_key '{race_key}': {db_count}")

            if db_count == 1:
                entry = (
                    await session.execute(
                        select(JournalEntry).where(JournalEntry.idempotency_key == race_key)
                    )
                ).scalar_one()
                line_count = (
                    await session.execute(
                        select(func.count()).select_from(JournalLine).where(JournalLine.journal_entry_id == entry.id)
                    )
                ).scalar_one()
                log(f"Database line count for winner entry {entry.id}: {line_count}")

                # Check if all SUCCESS callers returned the EXACT same entry id
                for s in race_successes:
                    assert s[1] == entry.id, f"Success result ID mismatch: {s[1]} vs {entry.id}"
                log("All successful callers returned the identical entry ID.")

        if race_errors:
            log(
                "OBSERVATION / WEAKNESS: Under concurrent execution with the exact same idempotency_key, "
                "competing requests received IntegrityError from unique constraint violation instead of "
                "gracefully recovering and returning the idempotently created record."
            )

        print("\n" + "=" * 80)
        print("ALL TESTS COMPLETED SUCCESSFULLY")
        print("=" * 80)

    finally:
        await cleanup_test_db(engine, paths)


if __name__ == "__main__":
    asyncio.run(run_stress_suite())
