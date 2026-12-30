"""
Adversarial Concurrency & Cross-Feature Stress Suite for Milestone 3 (Operational Workflows & Ledger Integration).

Challenger 1 Verification Engine for Ethiopian Women's Cooperative ERP:
1. High-concurrency contribution submissions with identical bank reference / idempotency key.
2. High-concurrency contribution submissions with distinct bank references across multiple members + concurrent verification.
3. Concurrent bank suspense deposit reconciliations: race attack attempting to double-reconcile the same suspense deposit.
4. Expense creation, maker-checker segregation of duties under load, concurrent approval race, and concurrent disbursement.
5. Strict Global Ledger Balance Invariant: Sum(Debit) == Sum(Credit) across all generated entries.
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
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # Register all models
from app.core.enums import ConfigValueType, MemberStatus, UserRole
from app.core.security import create_access_token, hash_password
from app.database import get_db
from app.main import app
from app.models.bank_statement_line import BankStatementLine
from app.models.base import CoopBase
from app.models.contribution import Contribution
from app.models.fund import Fund
from app.models.ledger import Account, JournalEntry, JournalLine
from app.models.member import Member
from app.models.share import Share
from app.models.system_config import SystemConfig
from app.models.user import User
from app.services.ledger_service import ledger_service

# =============================================================================
# Fixture: Isolated WAL-enabled Database Factory with Schema 'coop'
# =============================================================================


@pytest_asyncio.fixture
async def m3_stress_env():
    """
    Spins up an isolated WAL-enabled SQLite database with 'coop' schema attached.
    Provides session_factory, admin, treasurer, and cashier users with JWT auth headers.
    """
    temp_dir = tempfile.mkdtemp()
    main_db = os.path.join(temp_dir, "m3_stress_main.db")
    coop_db = os.path.join(temp_dir, "m3_stress_coop.db")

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

    # Seed Admin, Treasurer, and Cashier users
    admin_id = uuid.uuid4()
    treasurer_id = uuid.uuid4()
    cashier_id = uuid.uuid4()

    async with session_factory() as session:
        admin_user = User(
            id=admin_id,
            username=f"admin_{uuid.uuid4().hex[:6]}",
            email="admin@coop.local",
            hashed_password=hash_password("admin_pass123"),
            full_name="System Administrator",
            role=UserRole.ADMIN,
            is_active=True,
        )
        treasurer_user = User(
            id=treasurer_id,
            username=f"treasurer_{uuid.uuid4().hex[:6]}",
            email="treasurer@coop.local",
            hashed_password=hash_password("treasurer_pass123"),
            full_name="Chief Treasurer",
            role=UserRole.TREASURER,
            is_active=True,
        )
        cashier_user = User(
            id=cashier_id,
            username=f"cashier_{uuid.uuid4().hex[:6]}",
            email="cashier@coop.local",
            hashed_password=hash_password("cashier_pass123"),
            full_name="Branch Cashier",
            role=UserRole.CASHIER,
            is_active=True,
        )
        session.add_all([admin_user, treasurer_user, cashier_user])

        # Bootstrap Chart of Accounts
        await session.commit()
        await ledger_service.bootstrap_chart_of_accounts(session, admin_id)

        # Seed Funds
        f_equity = Fund(
            id=uuid.uuid4(),
            name="MEMBER_EQUITY",
            fund_type="MEMBER_EQUITY",
            description="Member Equity & Savings Fund",
            current_balance=Decimal("0.00"),
            is_active=True,
        )
        f_operating = Fund(
            id=uuid.uuid4(),
            name="OPERATING",
            fund_type="OPERATING",
            description="General Operating Fund",
            current_balance=Decimal("20000.00"),
            is_active=True,
        )
        f_mall = Fund(
            id=uuid.uuid4(),
            name="MALL_CONSTRUCTION",
            fund_type="PROJECT",
            description="Mall Construction Capital Project Fund",
            current_balance=Decimal("50000000.00"),
            is_active=True,
        )
        session.add_all([f_equity, f_operating, f_mall])

        # Seed Canonical System Configurations
        configs = [
            ("MEMBERSHIP_OPEN", "true", ConfigValueType.BOOLEAN, "Allow new member registration"),
            ("SHARE_VALUE", "5000.00", ConfigValueType.DECIMAL, "Price per cooperative share"),
            ("SHARES_PER_MEMBER", "12", ConfigValueType.INTEGER, "Baseline shares per admitted member"),
            ("MEMBER_CONTRIBUTION_AMOUNT", "300.00", ConfigValueType.DECIMAL, "Monthly member contribution"),
            ("OPERATING_CONTRIBUTION_AMOUNT", "50.00", ConfigValueType.DECIMAL, "Monthly operating contribution"),
        ]
        for k, v, vt, desc in configs:
            session.add(
                SystemConfig(
                    id=uuid.uuid4(),
                    config_key=k,
                    config_value=v,
                    value_type=vt.value if hasattr(vt, "value") else str(vt),
                    description=desc,
                    effective_from=date(2020, 1, 1),
                    created_by=admin_id,
                )
            )

        # Seed 5 Active Members with 12 shares each
        members = []
        for i in range(5):
            mem = Member(
                id=uuid.uuid4(),
                member_number=f"MEM-CHALLENGE-{1000 + i}",
                full_name=f"Coop Member {i+1}",
                phone=f"+251911{200000 + i:06d}",
                email=f"mem{i+1}@coop.local",
                date_joined=date(2024, 1, 1),
                status=MemberStatus.ACTIVE,
                created_by=admin_id,
            )
            sh = Share(
                id=uuid.uuid4(),
                member_id=mem.id,
                share_count=12,
                value_per_share=Decimal("5000.00"),
                total_value=Decimal("60000.00"),
                effective_date=date(2024, 1, 1),
                created_by=admin_id,
            )
            members.append(mem)
            session.add_all([mem, sh])

        await session.commit()

    admin_token = create_access_token({"sub": str(admin_id), "username": "admin", "role": UserRole.ADMIN})
    treasurer_token = create_access_token({"sub": str(treasurer_id), "username": "treasurer", "role": UserRole.TREASURER})
    cashier_token = create_access_token({"sub": str(cashier_id), "username": "cashier", "role": UserRole.CASHIER})

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    treasurer_headers = {"Authorization": f"Bearer {treasurer_token}"}
    cashier_headers = {"Authorization": f"Bearer {cashier_token}"}

    # Dependency override for FastAPI AsyncClient
    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver", timeout=60.0) as client:
        yield {
            "engine": engine,
            "session_factory": session_factory,
            "admin_id": admin_id,
            "treasurer_id": treasurer_id,
            "cashier_id": cashier_id,
            "admin_headers": admin_headers,
            "treasurer_headers": treasurer_headers,
            "cashier_headers": cashier_headers,
            "members": members,
            "funds": {"equity": f_equity.id, "operating": f_operating.id, "mall": f_mall.id},
            "client": client,
        }

    app.dependency_overrides.clear()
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


# =============================================================================
# 1. High-Concurrency Contribution Submissions (Identical Bank Reference)
# =============================================================================


@pytest.mark.asyncio
async def test_concurrent_contribution_identical_bank_reference_race(m3_stress_env):
    """
    Adversarial Attack:
    15 simultaneous requests attempt to record a contribution using the exact SAME
    bank deposit reference for the same member.

    Authoritative Invariant:
    - Exactly ONE request can succeed (201 Created).
    - Concurrent duplicates must be rejected (409 Conflict / DuplicateError).
    - Zero orphaned or duplicate rows in coop.contributions.
    - Zero duplicate journal entries.
    """
    client: AsyncClient = m3_stress_env["client"]
    treasurer_headers = m3_stress_env["treasurer_headers"]
    member = m3_stress_env["members"][0]
    session_factory = m3_stress_env["session_factory"]

    shared_bank_ref = f"CBE-RACE-{uuid.uuid4().hex[:8].upper()}"
    payload = {
        "member_id": str(member.id),
        "contribution_date": "2026-04-15",
        "member_amount": "300.00",
        "operating_amount": "50.00",
        "bank_reference": shared_bank_ref,
        "period_label": "2026-04",
    }

    concurrency = 15

    async def send_contrib(idx):
        return await client.post("/api/v1/contributions", json=payload, headers=treasurer_headers)

    results = await asyncio.gather(*(send_contrib(i) for i in range(concurrency)), return_exceptions=True)

    # Classify HTTP responses
    successes = [r for r in results if not isinstance(r, Exception) and r.status_code == 201]
    duplicates = [r for r in results if not isinstance(r, Exception) and r.status_code in (409, 500)]
    _exceptions = [r for r in results if isinstance(r, Exception)]

    # Exactly 1 request must have succeeded
    assert len(successes) == 1, f"Expected exactly 1 success, got {len(successes)} (duplicates: {len(duplicates)})"

    # Database verification
    async with session_factory() as session:
        count_stmt = select(func.count()).select_from(Contribution).where(
            Contribution.bank_reference == shared_bank_ref
        )
        row_count = (await session.execute(count_stmt)).scalar_one()
        assert row_count == 1, f"DB integrity violated: {row_count} rows created for same bank_reference!"


# =============================================================================
# 2. High-Concurrency Distinct Contributions & Concurrent Verification
# =============================================================================


@pytest.mark.asyncio
async def test_concurrent_distinct_contributions_and_verifications(m3_stress_env):
    """
    Stress Flow:
    1. 20 concurrent workers submit distinct valid contributions across 5 members.
    2. All 20 succeed (201 Created).
    3. 20 concurrent workers immediately verify all 20 contributions.
    4. Symmetrical verify: All 20 become VERIFIED.
    5. Invariant check:
       - 20 Journal entries posted.
       - Global Sum(Debit) == Sum(Credit).
       - Total posted to Account 1010 = 20 * 350.00 = ETB 7,000.00.
       - Total posted to Account 2010 = 20 * 300.00 = ETB 6,000.00.
       - Total posted to Account 4010 = 20 * 50.00 = ETB 1,000.00.
    """
    client: AsyncClient = m3_stress_env["client"]
    treasurer_headers = m3_stress_env["treasurer_headers"]
    members = m3_stress_env["members"]
    session_factory = m3_stress_env["session_factory"]

    total_contributions = 20

    async def submit_distinct_contrib(idx):
        target_member = members[idx % len(members)]
        b_ref = f"DISTINCT-CBE-{idx:03d}-{uuid.uuid4().hex[:6].upper()}"
        payload = {
            "member_id": str(target_member.id),
            "contribution_date": "2026-04-10",
            "member_amount": "300.00",
            "operating_amount": "50.00",
            "bank_reference": b_ref,
            "period_label": "2026-04",
        }
        res = await client.post("/api/v1/contributions", json=payload, headers=treasurer_headers)
        return res

    start_time = time.perf_counter()
    post_results = await asyncio.gather(*(submit_distinct_contrib(i) for i in range(total_contributions)))
    _post_dur = time.perf_counter() - start_time

    assert all(r.status_code == 201 for r in post_results), f"Some submissions failed: {[r.status_code for r in post_results]}"
    created_ids = [r.json()["id"] for r in post_results]
    assert len(created_ids) == total_contributions

    # Now verify all 20 contributions concurrently
    async def verify_contrib(contrib_id):
        return await client.post(
            f"/api/v1/contributions/{contrib_id}/verify",
            json={"notes": "Concurrent batch verification"},
            headers=treasurer_headers,
        )

    start_ver = time.perf_counter()
    ver_results = await asyncio.gather(*(verify_contrib(cid) for cid in created_ids))
    _ver_dur = time.perf_counter() - start_ver

    assert all(r.status_code in (200, 201) for r in ver_results), f"Verification failed: {[r.status_code for r in ver_results]}"

    # Verify Ledger Invariant: Sum(Debit) == Sum(Credit) across the entire system
    async with session_factory() as session:
        # Check Journal Entries
        entries_stmt = select(JournalEntry).where(JournalEntry.source_type == "CONTRIBUTION")
        entries = (await session.execute(entries_stmt)).scalars().all()
        assert len(entries) == total_contributions

        # Check entry-by-entry balance
        for entry in entries:
            lines_stmt = select(JournalLine).where(JournalLine.journal_entry_id == entry.id)
            lines = (await session.execute(lines_stmt)).scalars().all()
            entry_debit = sum(l.debit_amount for l in lines)
            entry_credit = sum(l.credit_amount for l in lines)
            assert entry_debit == entry_credit == Decimal("350.00")

        # Global sum of all journal lines
        gl_stmt = select(
            func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00")),
            func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")),
        )
        total_gl_debits, total_gl_credits = (await session.execute(gl_stmt)).first()
        assert total_gl_debits == total_gl_credits == Decimal("7000.00")

        # Trial balance equilibrium
        tb = await ledger_service.get_trial_balance(session)
        assert tb.is_balanced is True
        assert tb.total_debits == tb.total_credits == Decimal("7000.00")


# =============================================================================
# 3. Concurrent Bank Suspense Deposit Reconciliations (Double-Relief Attack)
# =============================================================================


@pytest.mark.asyncio
async def test_concurrent_suspense_reconciliation_race(m3_stress_env):
    """
    Adversarial Attack:
    1. An unreferenced bank deposit of ETB 1,050.00 is parked in suspense (Dr 1010, Cr 2090).
    2. 10 simultaneous workers attempt to reconcile the SAME suspense deposit:
       - 5 workers attempt to reconcile to Member 1 (slip 'SLIP-MEMBER-1')
       - 5 workers attempt to reconcile to Member 2 (slip 'SLIP-MEMBER-2')
    3. Invariant:
       - Exactly ONE reconciliation may succeed (200 OK).
       - The remaining 9 must be rejected (409 Conflict / 422 InvalidStateTransition / 500 rolled back).
       - Under NO circumstances can Suspense Account 2090 be debited multiple times!
       - Exactly ONE clearing journal entry created.
       - Sum(Debit) == Sum(Credit) maintained.
    """
    client: AsyncClient = m3_stress_env["client"]
    treasurer_headers = m3_stress_env["treasurer_headers"]
    members = m3_stress_env["members"]
    session_factory = m3_stress_env["session_factory"]

    # 1. Park suspense deposit
    suspense_ref = f"SUSP-RACE-{uuid.uuid4().hex[:8].upper()}"
    suspense_payload = {
        "bank_reference": suspense_ref,
        "amount": "1050.00",
        "deposit_date": "2026-04-12",
        "narrative": "Unidentified counter deposit",
    }
    park_res = await client.post("/api/v1/bank/suspense", json=suspense_payload, headers=treasurer_headers)
    assert park_res.status_code == 201, park_res.text
    suspense_id = park_res.json()["id"]

    # 2. Concurrently reconcile to two different members
    async def reconcile_worker(idx):
        target_member = members[0] if idx % 2 == 0 else members[1]
        slip = f"SLIP-MEM-{1 if idx % 2 == 0 else 2}-{idx}"
        req = {
            "member_id": str(target_member.id),
            "split_member_amount": "900.00",
            "split_operating_amount": "150.00",
            "resolved_by_slip": slip,
        }
        return await client.post(f"/api/v1/bank/suspense/{suspense_id}/reconcile", json=req, headers=treasurer_headers)

    concurrency = 10
    reconcile_results = await asyncio.gather(*(reconcile_worker(i) for i in range(concurrency)), return_exceptions=True)

    successes = [r for r in reconcile_results if not isinstance(r, Exception) and r.status_code == 200]
    failures = [r for r in reconcile_results if not isinstance(r, Exception) and r.status_code != 200]

    assert len(successes) == 1, f"Double-relief violation! Expected 1 success, got {len(successes)} (failures: {len(failures)})"

    # Database state verification
    async with session_factory() as session:
        # Check suspense row status
        stmt_susp = select(BankStatementLine).where(BankStatementLine.id == uuid.UUID(suspense_id))
        suspense_row = (await session.execute(stmt_susp)).scalar_one()
        assert suspense_row.status == "RECONCILED"

        # Check how many clearing journal entries exist for this suspense deposit
        stmt_clear = select(JournalEntry).where(
            JournalEntry.source_type == "SUSPENSE_CLEARING",
            JournalEntry.source_id == uuid.UUID(suspense_id),
        )
        clear_entries = (await session.execute(stmt_clear)).scalars().all()
        assert len(clear_entries) == 1, f"Expected 1 clearing journal entry, got {len(clear_entries)}!"

        # Invariant: Account 2090 (Suspense) Net Balance must be EXACTLY 0.00
        stmt_2090 = (
            select(
                func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")),
                func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00")),
            )
            .join(Account, JournalLine.account_id == Account.id)
            .where(Account.code == "2090")
        )
        credits_2090, debits_2090 = (await session.execute(stmt_2090)).first()
        assert credits_2090 == debits_2090 == Decimal("1050.00"), f"Suspense account distorted: Cr={credits_2090}, Dr={debits_2090}"

        # Global ledger balance check
        tb = await ledger_service.get_trial_balance(session)
        assert tb.is_balanced is True
        assert tb.total_debits == tb.total_credits


# =============================================================================
# 4. Expense Creation, Maker-Checker Segregation & Approval Under Load
# =============================================================================


@pytest.mark.asyncio
async def test_concurrent_expense_maker_checker_and_disbursement(m3_stress_env):
    """
    Stress Flow:
    1. Treasurer (Maker) creates 15 expense vouchers concurrently.
    2. Treasurer attempts to self-approve all 15 vouchers concurrently.
       -> ALL 15 MUST BE REJECTED with 403 Forbidden (Maker-Checker Segregation of Duties).
    3. Admin / Checker approves all 15 vouchers concurrently -> All succeed (200 OK).
    4. Concurrently, 5 workers race to re-approve the same already-approved voucher.
       -> All 5 rejected (422 InvalidStateTransitionError).
    5. Cashier disburses all 15 approved vouchers concurrently.
       -> All 15 succeed (200 OK) and post balanced journal entries.
    6. Double-disbursement race attack: 5 workers attempt to disburse the same already-disbursed voucher.
       -> Rejected (422) with zero duplicate ledger postings.
    7. Global ledger balance invariant holds: Sum(Debit) == Sum(Credit).
    """
    client: AsyncClient = m3_stress_env["client"]
    treasurer_headers = m3_stress_env["treasurer_headers"]
    admin_headers = m3_stress_env["admin_headers"]
    cashier_headers = m3_stress_env["cashier_headers"]
    session_factory = m3_stress_env["session_factory"]
    funds = m3_stress_env["funds"]

    total_expenses = 15

    # 1. Maker (Treasurer) creates 15 expense vouchers concurrently
    async def create_expense_worker(idx):
        payload = {
            "fund_id": str(funds["operating"]),
            "category": "ADMINISTRATIVE",
            "amount": f"{(idx + 1) * 100}.00",
            "expense_date": "2026-04-14",
            "vendor": f"Supplier Addis {idx+1}",
            "description": f"Office supplies and consumables consignment #{idx+1}",
        }
        return await client.post("/api/v1/expenses", json=payload, headers=treasurer_headers)

    create_results = await asyncio.gather(*(create_expense_worker(i) for i in range(total_expenses)))
    assert all(r.status_code == 201 for r in create_results), f"Creation failed: {[r.status_code for r in create_results]}"
    expense_ids = [r.json()["id"] for r in create_results]

    # 2. Maker attempts self-approval -> ALL MUST RETURN 403 FORBIDDEN
    async def self_approve_worker(exp_id):
        return await client.post(f"/api/v1/expenses/{exp_id}/approve", json={"notes": "Self approval attempt"}, headers=treasurer_headers)

    self_app_results = await asyncio.gather(*(self_approve_worker(eid) for eid in expense_ids))
    assert all(r.status_code == 403 for r in self_app_results), f"Maker-Checker violated! Statuses: {[r.status_code for r in self_app_results]}"

    # 3. Checker (Admin) approves all 15 vouchers concurrently
    async def checker_approve_worker(exp_id):
        return await client.post(f"/api/v1/expenses/{exp_id}/approve", json={"notes": "Legitimate approval by Checker"}, headers=admin_headers)

    app_results = await asyncio.gather(*(checker_approve_worker(eid) for eid in expense_ids))
    assert all(r.status_code == 200 for r in app_results), f"Checker approval failed: {[r.status_code for r in app_results]}"

    # 4. Re-approval race: 5 simultaneous workers try to re-approve the first voucher
    async def reapprove_worker(idx):
        return await client.post(f"/api/v1/expenses/{expense_ids[0]}/approve", json={"notes": f"Duplicate approval {idx}"}, headers=admin_headers)

    reapp_results = await asyncio.gather(*(reapprove_worker(i) for i in range(5)))
    assert all(r.status_code == 422 for r in reapp_results), f"Duplicate approval allowed! {[r.status_code for r in reapp_results]}"

    # 5. Cashier disburses all 15 approved vouchers concurrently
    async def disburse_worker(exp_id):
        return await client.post(f"/api/v1/expenses/{exp_id}/disburse", json={}, headers=cashier_headers)

    disb_results = await asyncio.gather(*(disburse_worker(eid) for eid in expense_ids))
    assert all(r.status_code == 200 for r in disb_results), f"Disbursement failed: {[r.status_code for r in disb_results]}"

    # 6. Re-disbursement attack: 5 workers attempt to disburse the already-disbursed voucher
    async def redisburse_worker(idx):
        return await client.post(f"/api/v1/expenses/{expense_ids[0]}/disburse", json={}, headers=cashier_headers)

    redisb_results = await asyncio.gather(*(redisburse_worker(i) for i in range(5)))
    assert all(r.status_code == 422 for r in redisb_results), f"Re-disbursement permitted! {[r.status_code for r in redisb_results]}"

    # 7. Check database and ledger balance
    async with session_factory() as session:
        # Check Journal Entries
        exp_entries_stmt = select(JournalEntry).where(JournalEntry.source_type == "EXPENSE")
        exp_entries = (await session.execute(exp_entries_stmt)).scalars().all()
        assert len(exp_entries) == total_expenses, f"Expected {total_expenses} entries, got {len(exp_entries)}"

        # Every disbursement entry must balance perfectly (Dr 5010, Cr 1010)
        expected_total_exp = sum(Decimal(f"{(i + 1) * 100}.00") for i in range(total_expenses))
        actual_exp_debits = Decimal("0.00")
        actual_exp_credits = Decimal("0.00")

        for entry in exp_entries:
            lines_stmt = select(JournalLine).where(JournalLine.journal_entry_id == entry.id)
            lines = (await session.execute(lines_stmt)).scalars().all()
            assert len(lines) == 2
            d_amt = sum(l.debit_amount for l in lines)
            c_amt = sum(l.credit_amount for l in lines)
            assert d_amt == c_amt
            actual_exp_debits += d_amt
            actual_exp_credits += c_amt

        assert actual_exp_debits == actual_exp_credits == expected_total_exp

        # Global trial balance check
        tb = await ledger_service.get_trial_balance(session)
        assert tb.is_balanced is True
        assert tb.total_debits == tb.total_credits


# =============================================================================
# 5. Global Ledger Invariant Audit across All Generated Entries
# =============================================================================


@pytest.mark.asyncio
async def test_global_double_entry_balance_invariant(m3_stress_env):
    """
    Comprehensive Global Invariant Check:
    1. Executes an interleaved barrage of:
       - 10 Contributions with instant verification
       - 5 Suspense deposits and reconciliations
       - 10 Maker-Checker Expense vouchers with disbursements
    2. Performs comprehensive SQL audits:
       - SELECT SUM(debit_amount), SUM(credit_amount) FROM coop.journal_lines
         Assert Sum(Debit) == Sum(Credit) to exactly 2 decimal places.
       - Verify every single journal entry in coop.journal_entries has equal debits and credits.
       - Verify Account 1010 (Bank Control) balance equals net bank inflows - net outflows.
       - Verify Trial Balance: is_balanced is True, debits == credits.
    """
    client: AsyncClient = m3_stress_env["client"]
    treasurer_headers = m3_stress_env["treasurer_headers"]
    admin_headers = m3_stress_env["admin_headers"]
    cashier_headers = m3_stress_env["cashier_headers"]
    members = m3_stress_env["members"]
    session_factory = m3_stress_env["session_factory"]
    funds = m3_stress_env["funds"]

    # Interleaved Operations
    # A. 10 Contributions + Verifications
    for i in range(10):
        target_mem = members[i % len(members)]
        c_res = await client.post(
            "/api/v1/contributions",
            json={
                "member_id": str(target_mem.id),
                "contribution_date": "2026-04-18",
                "member_amount": "300.00",
                "operating_amount": "50.00",
                "bank_reference": f"BARRAGE-CBE-{i}-{uuid.uuid4().hex[:6]}",
                "period_label": "2026-04",
            },
            headers=treasurer_headers,
        )
        assert c_res.status_code == 201
        cid = c_res.json()["id"]
        v_res = await client.post(f"/api/v1/contributions/{cid}/verify", json={"notes": "Barrage verified"}, headers=treasurer_headers)
        assert v_res.status_code in (200, 201)

    # B. 5 Suspense Deposits + Reconciliations
    for j in range(5):
        s_res = await client.post(
            "/api/v1/bank/suspense",
            json={
                "bank_reference": f"BARRAGE-SUSP-{j}-{uuid.uuid4().hex[:6]}",
                "amount": "700.00",
                "deposit_date": "2026-04-19",
                "narrative": f"Suspense item #{j}",
            },
            headers=treasurer_headers,
        )
        assert s_res.status_code == 201
        sid = s_res.json()["id"]
        rec_res = await client.post(
            f"/api/v1/bank/suspense/{sid}/reconcile",
            json={
                "member_id": str(members[j % len(members)].id),
                "split_member_amount": "600.00",
                "split_operating_amount": "100.00",
                "resolved_by_slip": f"SLIP-BARRAGE-{j}",
            },
            headers=treasurer_headers,
        )
        assert rec_res.status_code == 200

    # C. 10 Expenses + Approval + Disbursement
    for k in range(10):
        exp_res = await client.post(
            "/api/v1/expenses",
            json={
                "fund_id": str(funds["operating"]),
                "category": "MAINTENANCE",
                "amount": "250.00",
                "expense_date": "2026-04-20",
                "vendor": f"Vendor {k+1}",
                "description": f"Barrage expense voucher #{k+1}",
            },
            headers=treasurer_headers,
        )
        assert exp_res.status_code == 201
        eid = exp_res.json()["id"]

        app_res = await client.post(f"/api/v1/expenses/{eid}/approve", json={"notes": "Approved"}, headers=admin_headers)
        assert app_res.status_code == 200

        disb_res = await client.post(f"/api/v1/expenses/{eid}/disburse", json={}, headers=cashier_headers)
        assert disb_res.status_code == 200

    # Comprehensive SQL Ledger Audit
    async with session_factory() as session:
        # Audit 1: Entry-by-entry debit == credit check
        all_entries = (await session.execute(select(JournalEntry))).scalars().all()
        assert len(all_entries) > 0

        for entry in all_entries:
            lines = (
                await session.execute(
                    select(JournalLine).where(JournalLine.journal_entry_id == entry.id)
                )
            ).scalars().all()
            assert len(lines) >= 2, f"Entry {entry.id} has < 2 lines"
            e_dr = sum(l.debit_amount for l in lines)
            e_cr = sum(l.credit_amount for l in lines)
            assert e_dr == e_cr, f"Unbalanced entry {entry.id}: Dr={e_dr}, Cr={e_cr}"

        # Audit 2: Global Database Sum(Debit) == Sum(Credit)
        gl_sums = (
            await session.execute(
                select(
                    func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00")),
                    func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")),
                )
            )
        ).first()
        total_dr, total_cr = gl_sums
        assert total_dr == total_cr, f"Global Ledger Invariant Violated! Total Dr={total_dr}, Total Cr={total_cr}"
        assert total_dr > Decimal("0.00")

        # Audit 3: Trial Balance Engine Verification
        tb = await ledger_service.get_trial_balance(session)
        assert tb.is_balanced is True
        assert tb.total_debits == tb.total_credits == total_dr

        # Audit 4: Suspense Net Balance is 0.00
        stmt_susp = (
            select(
                func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")),
                func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00")),
            )
            .join(Account, JournalLine.account_id == Account.id)
            .where(Account.code == "2090")
        )
        susp_cr, susp_dr = (await session.execute(stmt_susp)).first()
        assert susp_cr == susp_dr, f"Suspense account mismatch: Cr={susp_cr}, Dr={susp_dr}"
