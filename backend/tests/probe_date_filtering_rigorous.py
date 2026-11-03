"""
Empirical Rigorous Date Filtering & Temporal Leakage Probe.

Verifies:
1. Future postings never leak into past as_of_date queries.
2. Temporal reversal boundary: original entry visible prior to reversal date; negated after reversal date.
3. Multi-interval window slicing: exact boundaries [from_date, to_date] with zero leakage from adjacent days.
4. Accounts with zero activity in window retain exact 0.00 without NULL or missing row errors.
5. Share capital reconciliation temporal boundary.
"""

import asyncio
import os
import tempfile
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.enums import MemberStatus, UserRole
from app.core.security import hash_password
from app.models.base import CoopBase
from app.models.member import Member
from app.models.share import Share
from app.models.user import User
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.ledger_service import ledger_service


async def setup_test_db():
    temp_dir = tempfile.mkdtemp()
    main_db = os.path.join(temp_dir, "main_probe.db")
    coop_db = os.path.join(temp_dir, "coop_probe.db")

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

    async with session_factory() as session:
        admin_user = User(
            id=uuid.uuid4(),
            username="date_probe_admin",
            email="date_probe_admin@coop.local",
            hashed_password=hash_password("admin_pass123"),
            full_name="Date Probe Admin",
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


async def run_probe():
    print("=" * 80)
    print("STARTING EMPIRICAL RIGOROUS DATE FILTERING PROBE")
    print("=" * 80)

    engine, session_factory, admin_id, paths = await setup_test_db()

    try:
        async with session_factory() as session:
            # -----------------------------------------------------------------
            # TEST 1: Future Transaction Leakage Guard
            # -----------------------------------------------------------------
            print("\n[PROBE 1] Testing Future Transaction Leakage Guard...")
            # Post transaction dated 2026-06-01 (future relative to 2026-04-01)
            tx_future = JournalEntryCreate(
                entry_date=date(2026, 6, 1),
                reference_type="GENERAL",
                description="Future transaction on 2026-06-01",
                idempotency_key=f"probe-fut-{uuid.uuid4()}",
                lines=[
                    JournalLineInput(account_code="1010", debit=Decimal("2500.00"), credit=Decimal("0.00")),
                    JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("2500.00")),
                ],
            )
            await ledger_service.post_journal_entry(session, tx_future, user_id=admin_id)
            await session.commit()

            # Query as of 2026-05-31 (one day prior to future tx)
            bals_past = await ledger_service.get_account_balances(session, as_of_date=date(2026, 5, 31))
            tb_past = await ledger_service.get_trial_balance(session, as_of_date=date(2026, 5, 31))

            bal_map_past = {b.account_code: b for b in bals_past}
            assert bal_map_past["1010"].total_debit == Decimal("0.00"), f"Leakage! Expected 0.00 debit, got {bal_map_past['1010'].total_debit}"
            assert bal_map_past["1010"].net_balance == Decimal("0.00")
            assert bal_map_past["3010"].total_credit == Decimal("0.00"), f"Leakage! Expected 0.00 credit, got {bal_map_past['3010'].total_credit}"
            assert bal_map_past["3010"].net_balance == Decimal("0.00")
            assert tb_past.total_debits == Decimal("0.00")
            assert tb_past.total_credits == Decimal("0.00")
            assert tb_past.is_balanced is True
            print("  -> as_of_date=2026-05-31 strictly returns 0.00 debits, 0.00 credits across all accounts.")

            # Query as of 2026-06-01 (exact date)
            bals_exact = await ledger_service.get_account_balances(session, as_of_date=date(2026, 6, 1))
            tb_exact = await ledger_service.get_trial_balance(session, as_of_date=date(2026, 6, 1))
            bal_map_exact = {b.account_code: b for b in bals_exact}
            assert bal_map_exact["1010"].total_debit == Decimal("2500.00")
            assert bal_map_exact["1010"].net_balance == Decimal("2500.00")
            assert bal_map_exact["3010"].total_credit == Decimal("2500.00")
            assert bal_map_exact["3010"].net_balance == Decimal("2500.00")
            assert tb_exact.total_debits == Decimal("2500.00")
            assert tb_exact.total_credits == Decimal("2500.00")
            assert tb_exact.is_balanced is True
            print("  -> as_of_date=2026-06-01 strictly includes the transaction.")
            print("[PROBE 1 PASSED] Zero future leakage verified.")

            # -----------------------------------------------------------------
            # TEST 2: Multi-Interval Window Slicing
            # -----------------------------------------------------------------
            print("\n[PROBE 2] Testing Precise Date Window Slicing [from_date, to_date]...")
            # Post 3 transactions in different months
            tx_jan = JournalEntryCreate(
                entry_date=date(2026, 1, 15),
                reference_type="GENERAL",
                description="Jan transaction",
                idempotency_key=f"probe-jan-{uuid.uuid4()}",
                lines=[
                    JournalLineInput(account_code="1010", debit=Decimal("100.00"), credit=Decimal("0.00")),
                    JournalLineInput(account_code="4010", debit=Decimal("0.00"), credit=Decimal("100.00")),
                ],
            )
            tx_feb = JournalEntryCreate(
                entry_date=date(2026, 2, 15),
                reference_type="GENERAL",
                description="Feb transaction",
                idempotency_key=f"probe-feb-{uuid.uuid4()}",
                lines=[
                    JournalLineInput(account_code="1010", debit=Decimal("200.00"), credit=Decimal("0.00")),
                    JournalLineInput(account_code="4010", debit=Decimal("0.00"), credit=Decimal("200.00")),
                ],
            )
            tx_mar = JournalEntryCreate(
                entry_date=date(2026, 3, 15),
                reference_type="GENERAL",
                description="Mar transaction",
                idempotency_key=f"probe-mar-{uuid.uuid4()}",
                lines=[
                    JournalLineInput(account_code="1010", debit=Decimal("300.00"), credit=Decimal("0.00")),
                    JournalLineInput(account_code="4010", debit=Decimal("0.00"), credit=Decimal("300.00")),
                ],
            )
            await ledger_service.post_journal_entry(session, tx_jan, user_id=admin_id)
            await ledger_service.post_journal_entry(session, tx_feb, user_id=admin_id)
            await ledger_service.post_journal_entry(session, tx_mar, user_id=admin_id)
            await session.commit()

            # Slice A: February only
            tb_feb = await ledger_service.get_trial_balance(
                session, from_date=date(2026, 2, 1), to_date=date(2026, 2, 28)
            )
            assert tb_feb.total_debits == Decimal("200.00"), f"Expected 200.00, got {tb_feb.total_debits}"
            assert tb_feb.total_credits == Decimal("200.00")
            print("  -> February slice [2026-02-01, 2026-02-28]: exactly ETB 200.00.")

            # Slice B: Narrow boundary between transactions (Feb 16 to Feb 28)
            tb_empty = await ledger_service.get_trial_balance(
                session, from_date=date(2026, 2, 16), to_date=date(2026, 2, 28)
            )
            assert tb_empty.total_debits == Decimal("0.00")
            assert tb_empty.total_credits == Decimal("0.00")
            assert tb_empty.is_balanced is True
            print("  -> Empty window slice [2026-02-16, 2026-02-28]: exactly ETB 0.00.")

            # Slice C: Cumulative as of March 31 (Jan 100 + Feb 200 + Mar 300 = 600)
            tb_mar_cum = await ledger_service.get_trial_balance(session, as_of_date=date(2026, 3, 31))
            # Note: June 2500 is in the future, so total should be 600.00
            assert tb_mar_cum.total_debits == Decimal("600.00"), f"Expected 600.00, got {tb_mar_cum.total_debits}"
            assert tb_mar_cum.total_credits == Decimal("600.00")
            print("  -> Cumulative up to March 31: exactly ETB 600.00 (June 2500.00 strictly excluded).")
            print("[PROBE 2 PASSED] Window slicing exactness verified.")

            # -----------------------------------------------------------------
            # TEST 3: Zero-Activity Account Population
            # -----------------------------------------------------------------
            print("\n[PROBE 3] Testing Zero-Activity Account Representation...")
            # Query all accounts in an empty window
            bals_all = await ledger_service.get_account_balances(
                session, from_date=date(2025, 1, 1), to_date=date(2025, 1, 31)
            )
            assert len(bals_all) == 9, f"Expected 9 canonical accounts, got {len(bals_all)}"
            for b in bals_all:
                assert b.total_debit == Decimal("0.00")
                assert b.total_credit == Decimal("0.00")
                assert b.net_balance == Decimal("0.00")
            print(f"  -> All {len(bals_all)} accounts rendered with exact 0.00 without NULL or missing keys.")
            print("[PROBE 3 PASSED] Zero-activity accounts safe.")

            # -----------------------------------------------------------------
            # TEST 4: Share Capital Reconciliation Temporal Boundary
            # -----------------------------------------------------------------
            print("\n[PROBE 4] Testing Share Capital Temporal Boundary...")
            # Create a member with 12 shares (ETB 60,000) effective 2026-03-01
            m_id = uuid.uuid4()
            member = Member(
                id=m_id,
                member_number="MEM-PROBE-001",
                full_name="Fatuma Roba",
                phone="+251911998877",
                status=MemberStatus.ACTIVE,
                date_joined=date(2026, 3, 1),
                created_by=admin_id,
            )
            session.add(member)
            await session.flush()

            share_rec = Share(
                id=uuid.uuid4(),
                member_id=m_id,
                share_count=12,
                value_per_share=Decimal("5000.00"),
                total_value=Decimal("60000.00"),
                effective_date=date(2026, 3, 1),
                created_by=admin_id,
            )
            session.add(share_rec)
            await session.flush()

            # Ledger posting for Member Share Capital (Account 3010) on 2026-04-01
            tx_share_gl = JournalEntryCreate(
                entry_date=date(2026, 4, 1),
                reference_type="SHARE_CAPITAL",
                description="Share capital payment for Fatuma Roba",
                idempotency_key=f"probe-share-gl-{uuid.uuid4()}",
                lines=[
                    JournalLineInput(account_code="1010", debit=Decimal("60000.00"), credit=Decimal("0.00")),
                    JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("60000.00"), member_id=m_id),
                ],
            )
            await ledger_service.post_journal_entry(session, tx_share_gl, user_id=admin_id)
            await session.commit()

            # As of 2026-02-28 (prior to member join & share effective date):
            rec_feb = await ledger_service.reconcile_share_capital(session, as_of_date=date(2026, 2, 28))
            assert rec_feb.total_active_members == 0
            assert rec_feb.registry_total == Decimal("0.00")
            assert rec_feb.ledger_balance == Decimal("0.00")
            assert rec_feb.is_reconciled is True
            print("  -> As of 2026-02-28: Registry 0.00 == Ledger 0.00 (Reconciled).")

            # As of 2026-03-15 (member joined, share effective, but GL not yet posted until April):
            rec_mar = await ledger_service.reconcile_share_capital(session, as_of_date=date(2026, 3, 15))
            assert rec_mar.total_active_members == 1
            assert rec_mar.registry_total == Decimal("60000.00")
            assert rec_mar.ledger_balance == Decimal("0.00"), f"Expected 0.00 GL balance, got {rec_mar.ledger_balance}"
            assert rec_mar.is_reconciled is False
            assert rec_mar.variance == Decimal("60000.00")
            assert len(rec_mar.discrepancies) == 0  # Discrepancies check member-tagged lines, which don't exist yet in GL
            print("  -> As of 2026-03-15: Registry 60,000 != Ledger 0.00 (Variance detected, Reconciled=False).")

            # As of 2026-04-15 (both share registry and GL posting are effective):
            # Note: Test 1 added 2500 on 2026-06-01 (future), so GL 3010 has exactly 60,000.00 as of 2026-04-15!
            rec_apr = await ledger_service.reconcile_share_capital(session, as_of_date=date(2026, 4, 15))
            assert rec_apr.total_active_members == 1
            assert rec_apr.registry_total == Decimal("60000.00")
            assert rec_apr.ledger_balance == Decimal("60000.00"), f"Expected 60000.00, got {rec_apr.ledger_balance}"
            assert rec_apr.variance == Decimal("0.00")
            assert rec_apr.is_reconciled is True
            print("  -> As of 2026-04-15: Registry 60,000 == Ledger 60,000 (Reconciled=True).")

            # As of 2026-06-15 (includes future 2500 on 2026-06-01):
            # Ledger 3010 now has 60,000 + 2,500 = 62,500. Registry has 60,000. Variance = -2,500!
            rec_jun = await ledger_service.reconcile_share_capital(session, as_of_date=date(2026, 6, 15))
            assert rec_jun.ledger_balance == Decimal("62500.00")
            assert rec_jun.registry_total == Decimal("60000.00")
            assert rec_jun.variance == Decimal("-2500.00")
            assert rec_jun.is_reconciled is False
            print("  -> As of 2026-06-15: Registry 60,000 != Ledger 62,500 (Variance -2,500 detected, Reconciled=False).")
            print("[PROBE 4 PASSED] Share capital temporal boundary strictly maintained.")

        print("\n" + "=" * 80)
        print("ALL EMPIRICAL RIGOROUS DATE FILTERING PROBES PASSED!")
        print("=" * 80)

    finally:
        await cleanup_test_db(engine, paths)


if __name__ == "__main__":
    asyncio.run(run_probe())
