"""
Settlements REST API Test Suite (Milestone 2).

Covers:
    - POST /api/v1/settlements (Create settlement in PENDING_APPROVAL, UBR-1, UBR-8)
    - POST /api/v1/settlements/{id}/approve (Maker-Checker guard, RBAC)
    - POST /api/v1/settlements/{id}/disburse (UBR-1 waiting period, balanced journal posting)
    - GET /api/v1/settlements/{id} (Detail retrieval)
    - GET /api/v1/settlements (List & filtering by member_id and status)
    - RBAC enforcement across ADMIN, OFFICER, CASHIER, AUDITOR, VIEWER
    - Concurrent idempotency collision handling and API replay
"""

import asyncio
import os
import tempfile
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.core.enums import MemberStatus, UserRole
from app.models.base import CoopBase
from app.models.ledger import JournalEntry, JournalLine
from app.models.member import Member
from app.models.user import User
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.ledger_service import ledger_service


@pytest_asyncio.fixture
async def active_member(db_session: AsyncSession, admin_user: User) -> Member:
    """Create and persist an active member for settlements testing."""
    member = Member(
        id=uuid.uuid4(),
        member_number=f"MEM-{uuid.uuid4().hex[:6].upper()}",
        full_name="Abebe Bikila",
        phone=f"+251911{uuid.uuid4().hex[:6]}",
        status=MemberStatus.ACTIVE,
        date_joined=date(2026, 1, 1),
        created_by=admin_user.id,
    )
    db_session.add(member)
    await db_session.commit()
    await db_session.refresh(member)
    return member


@pytest_asyncio.fixture
async def second_member(db_session: AsyncSession, admin_user: User) -> Member:
    """Create and persist a second active member for filtering tests."""
    member = Member(
        id=uuid.uuid4(),
        member_number=f"MEM-{uuid.uuid4().hex[:6].upper()}",
        full_name="Haile Gebrselassie",
        phone=f"+251922{uuid.uuid4().hex[:6]}",
        status=MemberStatus.ACTIVE,
        date_joined=date(2026, 1, 15),
        created_by=admin_user.id,
    )
    db_session.add(member)
    await db_session.commit()
    await db_session.refresh(member)
    return member


# =============================================================================
# 1. Settlement Creation (POST /api/v1/settlements)
# =============================================================================


@pytest.mark.asyncio
async def test_create_settlement_api_success(
    client: AsyncClient,
    admin_headers: dict[str, str],
    active_member: Member,
):
    """Admin creates a new settlement request in PENDING_APPROVAL status."""
    payload = {
        "member_id": str(active_member.id),
        "settlement_type": "EXIT_SETTLEMENT",
        "total_approved_amount": "60000.00",
        "waiting_period_end_date": (date.today() - timedelta(days=5)).isoformat(),
        "notes": "Board resolution 2026-B-01",
    }
    resp = await client.post("/api/v1/settlements", json=payload, headers=admin_headers)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["member_id"] == str(active_member.id)
    assert data["member_number"] == active_member.member_number
    assert data["member_name"] == active_member.full_name
    assert data["status"] == "PENDING_APPROVAL"
    assert data["settlement_type"] == "EXIT_SETTLEMENT"
    assert data["total_approved_amount"] == "60000.00"
    assert data["paid_amount"] == "0.00"
    assert data["approved_by"] is None
    assert data["journal_entry_id"] is None


@pytest.mark.asyncio
async def test_create_settlement_cashier_success(
    client: AsyncClient,
    cashier_headers: dict[str, str],
    active_member: Member,
):
    """Cashier is authorized to create a settlement request."""
    payload = {
        "member_id": str(active_member.id),
        "settlement_type": "EXIT_SETTLEMENT",
        "total_approved_amount": "45000.00",
    }
    resp = await client.post("/api/v1/settlements", json=payload, headers=cashier_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "PENDING_APPROVAL"
    assert data["total_approved_amount"] == "45000.00"


@pytest.mark.asyncio
async def test_create_settlement_partial_withdrawal_ubr8_rejection(
    client: AsyncClient,
    admin_headers: dict[str, str],
    active_member: Member,
):
    """UBR-8: PARTIAL_WITHDRAWAL is rejected by default per policy quarantine."""
    payload = {
        "member_id": str(active_member.id),
        "settlement_type": "PARTIAL_WITHDRAWAL",
        "total_approved_amount": "10000.00",
    }
    resp = await client.post("/api/v1/settlements", json=payload, headers=admin_headers)
    assert resp.status_code == 422
    assert "UBR-8" in str(resp.json()) or "Partial withdrawal is quarantined" in str(resp.json())


@pytest.mark.asyncio
async def test_create_settlement_nonexistent_member(
    client: AsyncClient,
    admin_headers: dict[str, str],
):
    """Creating settlement for non-existent member returns 404."""
    payload = {
        "member_id": str(uuid.uuid4()),
        "settlement_type": "EXIT_SETTLEMENT",
        "total_approved_amount": "5000.00",
    }
    resp = await client.post("/api/v1/settlements", json=payload, headers=admin_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_create_settlement_unauthorized_roles(
    client: AsyncClient,
    auditor_headers: dict[str, str],
    viewer_headers: dict[str, str],
    active_member: Member,
):
    """Auditor and Viewer roles cannot create settlements (403 Forbidden)."""
    payload = {
        "member_id": str(active_member.id),
        "settlement_type": "EXIT_SETTLEMENT",
        "total_approved_amount": "10000.00",
    }
    resp_auditor = await client.post("/api/v1/settlements", json=payload, headers=auditor_headers)
    assert resp_auditor.status_code == 403

    resp_viewer = await client.post("/api/v1/settlements", json=payload, headers=viewer_headers)
    assert resp_viewer.status_code == 403


# =============================================================================
# 2. Maker-Checker Settlement Approval (POST /api/v1/settlements/{id}/approve)
# =============================================================================


@pytest.mark.asyncio
async def test_maker_checker_prohibits_self_approval_via_api(
    client: AsyncClient,
    admin_headers: dict[str, str],
    active_member: Member,
):
    """Maker-Checker guard: Admin who created settlement cannot approve it (403 Forbidden)."""
    # 1. Admin creates settlement
    create_resp = await client.post(
        "/api/v1/settlements",
        json={
            "member_id": str(active_member.id),
            "settlement_type": "EXIT_SETTLEMENT",
            "total_approved_amount": "60000.00",
        },
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    settlement_id = create_resp.json()["id"]

    # 2. Same admin attempts to approve
    approve_resp = await client.post(
        f"/api/v1/settlements/{settlement_id}/approve",
        json={"notes": "Self approval attempt"},
        headers=admin_headers,
    )
    assert approve_resp.status_code == 403
    assert "Maker-checker violation" in str(approve_resp.json())


@pytest.mark.asyncio
async def test_checker_approval_success_via_api(
    client: AsyncClient,
    admin_headers: dict[str, str],
    officer_headers: dict[str, str],
    officer_user: User,
    active_member: Member,
):
    """Checker (Officer) approves settlement created by Admin."""
    create_resp = await client.post(
        "/api/v1/settlements",
        json={
            "member_id": str(active_member.id),
            "settlement_type": "EXIT_SETTLEMENT",
            "total_approved_amount": "60000.00",
        },
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    settlement_id = create_resp.json()["id"]

    approve_resp = await client.post(
        f"/api/v1/settlements/{settlement_id}/approve",
        json={"notes": "Approved by Officer Checker"},
        headers=officer_headers,
    )
    assert approve_resp.status_code == 200
    data = approve_resp.json()
    assert data["status"] == "APPROVED"
    assert data["approved_by"] == str(officer_user.id)
    assert data["approved_at"] is not None


@pytest.mark.asyncio
async def test_cashier_cannot_approve_settlement(
    client: AsyncClient,
    admin_headers: dict[str, str],
    cashier_headers: dict[str, str],
    active_member: Member,
):
    """Segregation of Duties: Cashier cannot approve settlements (403 Forbidden)."""
    create_resp = await client.post(
        "/api/v1/settlements",
        json={
            "member_id": str(active_member.id),
            "settlement_type": "EXIT_SETTLEMENT",
            "total_approved_amount": "30000.00",
        },
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    settlement_id = create_resp.json()["id"]

    approve_resp = await client.post(
        f"/api/v1/settlements/{settlement_id}/approve",
        json={"notes": "Cashier approval attempt"},
        headers=cashier_headers,
    )
    assert approve_resp.status_code == 403


# =============================================================================
# 3. Disbursement & Double-Entry Ledger Posting (POST /api/v1/settlements/{id}/disburse)
# =============================================================================


@pytest.mark.asyncio
async def test_disburse_settlement_posts_balanced_ledger_entry_via_api(
    client: AsyncClient,
    admin_headers: dict[str, str],
    officer_headers: dict[str, str],
    cashier_headers: dict[str, str],
    cashier_user: User,
    active_member: Member,
    seeded_accounts,
    db_session: AsyncSession,
):
    """
    Full lifecycle:
    1. Admin creates settlement.
    2. Officer approves settlement.
    3. Cashier disburses settlement.
    4. Verified balanced double-entry ledger entry is posted (Dr 2010, Cr 1010).
    """
    create_resp = await client.post(
        "/api/v1/settlements",
        json={
            "member_id": str(active_member.id),
            "settlement_type": "EXIT_SETTLEMENT",
            "total_approved_amount": "60000.00",
            "waiting_period_end_date": (date.today() - timedelta(days=1)).isoformat(),
        },
        headers=admin_headers,
    )
    settlement_id = create_resp.json()["id"]

    await client.post(
        f"/api/v1/settlements/{settlement_id}/approve",
        headers=officer_headers,
    )

    disburse_payload = {
        "amount": "60000.00",
        "payment_date": date.today().isoformat(),
        "bank_reference": "CBE-TXN-998877",
        "notes": "Full payout via CBE Transfer",
    }
    disburse_resp = await client.post(
        f"/api/v1/settlements/{settlement_id}/disburse",
        json=disburse_payload,
        headers=cashier_headers,
    )
    assert disburse_resp.status_code == 200, disburse_resp.text
    data = disburse_resp.json()
    assert data["status"] == "PAID"
    assert data["paid_amount"] == "60000.00"
    assert data["disbursed_by"] == str(cashier_user.id)
    assert data["paid_at"] is not None
    assert data["journal_entry_id"] is not None

    # Verify Journal Entry in Database
    entry_id = uuid.UUID(data["journal_entry_id"])
    stmt = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines).selectinload(JournalLine.account))
        .where(JournalEntry.id == entry_id)
    )
    entry = (await db_session.execute(stmt)).scalar_one_or_none()
    assert entry is not None
    assert entry.source_type == "MEMBER_SETTLEMENT"
    assert len(entry.lines) == 2

    # Verify balanced double-entry: Dr 2010 (Member Refundable), Cr 1010 (Bank)
    line_map = {l.account.code: l for l in entry.lines}
    assert "2010" in line_map
    assert "1010" in line_map
    assert line_map["2010"].debit_amount == Decimal("60000.00")
    assert line_map["2010"].credit_amount == Decimal("0.00")
    assert line_map["2010"].member_id == active_member.id
    assert line_map["1010"].debit_amount == Decimal("0.00")
    assert line_map["1010"].credit_amount == Decimal("60000.00")


@pytest.mark.asyncio
async def test_disbursement_before_waiting_period_rejected_via_api(
    client: AsyncClient,
    admin_headers: dict[str, str],
    officer_headers: dict[str, str],
    active_member: Member,
    seeded_accounts,
):
    """UBR-1: Disbursement before waiting period ends must be rejected (422)."""
    future_date = date.today() + timedelta(days=30)
    create_resp = await client.post(
        "/api/v1/settlements",
        json={
            "member_id": str(active_member.id),
            "settlement_type": "EXIT_SETTLEMENT",
            "total_approved_amount": "60000.00",
            "waiting_period_end_date": future_date.isoformat(),
        },
        headers=admin_headers,
    )
    settlement_id = create_resp.json()["id"]

    await client.post(
        f"/api/v1/settlements/{settlement_id}/approve",
        headers=officer_headers,
    )

    disburse_resp = await client.post(
        f"/api/v1/settlements/{settlement_id}/disburse",
        json={
            "amount": "60000.00",
            "payment_date": date.today().isoformat(),
            "bank_reference": "TXN-EARLY",
        },
        headers=officer_headers,
    )
    assert disburse_resp.status_code == 422
    assert "waiting period" in str(disburse_resp.json())


@pytest.mark.asyncio
async def test_disbursement_exceeding_approved_amount_rejected_via_api(
    client: AsyncClient,
    admin_headers: dict[str, str],
    officer_headers: dict[str, str],
    active_member: Member,
    seeded_accounts,
):
    """Disbursing more than remaining approved amount must be rejected (422)."""
    create_resp = await client.post(
        "/api/v1/settlements",
        json={
            "member_id": str(active_member.id),
            "settlement_type": "EXIT_SETTLEMENT",
            "total_approved_amount": "50000.00",
        },
        headers=admin_headers,
    )
    settlement_id = create_resp.json()["id"]

    await client.post(
        f"/api/v1/settlements/{settlement_id}/approve",
        headers=officer_headers,
    )

    disburse_resp = await client.post(
        f"/api/v1/settlements/{settlement_id}/disburse",
        json={
            "amount": "50000.01",
            "payment_date": date.today().isoformat(),
            "bank_reference": "TXN-OVERPAY",
        },
        headers=officer_headers,
    )
    assert disburse_resp.status_code == 422
    assert "exceeds remaining approved" in str(disburse_resp.json())


# =============================================================================
# 4. Detail Retrieval & Filtered Listing (GET /api/v1/settlements)
# =============================================================================


@pytest.mark.asyncio
async def test_get_settlement_detail_and_auditor_access(
    client: AsyncClient,
    admin_headers: dict[str, str],
    auditor_headers: dict[str, str],
    active_member: Member,
):
    """Auditor has read-only access to retrieve settlement details."""
    create_resp = await client.post(
        "/api/v1/settlements",
        json={
            "member_id": str(active_member.id),
            "settlement_type": "EXIT_SETTLEMENT",
            "total_approved_amount": "60000.00",
        },
        headers=admin_headers,
    )
    settlement_id = create_resp.json()["id"]

    # Auditor GET detail -> 200 OK
    get_resp = await client.get(f"/api/v1/settlements/{settlement_id}", headers=auditor_headers)
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert data["id"] == settlement_id
    assert data["member_number"] == active_member.member_number

    # Auditor POST attempt -> 403 Forbidden
    post_resp = await client.post(
        "/api/v1/settlements",
        json={
            "member_id": str(active_member.id),
            "settlement_type": "EXIT_SETTLEMENT",
            "total_approved_amount": "60000.00",
        },
        headers=auditor_headers,
    )
    assert post_resp.status_code == 403


@pytest.mark.asyncio
async def test_filter_settlements_by_member_and_status(
    client: AsyncClient,
    admin_headers: dict[str, str],
    officer_headers: dict[str, str],
    active_member: Member,
    second_member: Member,
):
    """Filter settlements list by member_id and status."""
    # S1: member 1, PENDING_APPROVAL
    await client.post(
        "/api/v1/settlements",
        json={"member_id": str(active_member.id), "total_approved_amount": "60000.00"},
        headers=admin_headers,
    )
    # S2: member 2, APPROVED
    s2 = (await client.post(
        "/api/v1/settlements",
        json={"member_id": str(second_member.id), "total_approved_amount": "60000.00"},
        headers=admin_headers,
    )).json()
    await client.post(f"/api/v1/settlements/{s2['id']}/approve", headers=officer_headers)

    # Filter by member 1
    resp_m1 = await client.get(f"/api/v1/settlements?member_id={active_member.id}", headers=admin_headers)
    assert resp_m1.status_code == 200
    items_m1 = resp_m1.json()
    assert all(item["member_id"] == str(active_member.id) for item in items_m1)

    # Filter by status APPROVED
    resp_app = await client.get("/api/v1/settlements?status=APPROVED", headers=admin_headers)
    assert resp_app.status_code == 200
    items_app = resp_app.json()
    assert all(item["status"] == "APPROVED" for item in items_app)
    assert any(item["id"] == s2["id"] for item in items_app)


# =============================================================================
# 5. Concurrent Idempotency Race & API Replay Tests
# =============================================================================


@pytest.mark.asyncio
async def test_concurrent_idempotency_race():
    """
    Verify concurrent postings with identical idempotency_key resolve gracefully.
    Winner commits, concurrent competitors detect collision, return winner's committed entry with zero 500/exceptions.
    """
    temp_dir = tempfile.mkdtemp()
    main_db = os.path.join(temp_dir, "race_main.db")
    coop_db = os.path.join(temp_dir, "race_coop.db")

    engine = create_async_engine(
        f"sqlite+aiosqlite:///{main_db}",
        connect_args={"timeout": 60.0},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def attach_coop_schema(dbapi_conn, connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute(f"ATTACH DATABASE '{coop_db}' AS coop")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=60000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    try:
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
            db_admin = User(
                id=uuid.uuid4(),
                username=f"admin_{uuid.uuid4().hex[:6]}",
                email="admin_race@coop.local",
                role=UserRole.ADMIN,
                full_name="Admin Race",
                hashed_password="hash",
                is_active=True,
            )
            session.add(db_admin)
            await session.commit()
            await ledger_service.bootstrap_chart_of_accounts(session, db_admin.id)
            await session.commit()

        idempotency_key = f"RACE-{uuid.uuid4()}"
        race_payload = JournalEntryCreate(
            entry_date=date.today(),
            reference_type="GENERAL",
            description="Concurrent idempotency race payload",
            idempotency_key=idempotency_key,
            lines=[
                JournalLineInput(account_code="1010", debit=Decimal("150.00"), credit=Decimal("0.00")),
                JournalLineInput(account_code="3010", debit=Decimal("0.00"), credit=Decimal("150.00")),
            ],
        )

        async def worker_race():
            async with session_factory() as session:
                try:
                    entry = await ledger_service.post_journal_entry(session, race_payload, user_id=db_admin.id)
                    await session.commit()
                    return ("SUCCESS", entry.id)
                except Exception as e:
                    await session.rollback()
                    return ("EXCEPTION", type(e).__name__, str(e))

        results = await asyncio.gather(*(worker_race() for _ in range(10)))
        successes = [r for r in results if r[0] == "SUCCESS"]
        assert len(successes) == 10, f"Expected 10 successes, got {results}"
        entry_ids = {r[1] for r in successes}
        assert len(entry_ids) == 1
    finally:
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


@pytest.mark.asyncio
async def test_api_idempotency_replay(
    client: AsyncClient,
    admin_headers: dict[str, str],
    seeded_accounts,
):
    """Posting identical idempotency_key sequentially via API returns 200/201 and identical entry ID."""
    idempotency_key = f"API-REPLAY-{uuid.uuid4()}"
    payload = {
        "entry_date": date.today().isoformat(),
        "reference_type": "GENERAL",
        "description": "API Replay Test",
        "idempotency_key": idempotency_key,
        "lines": [
            {"account_code": "1010", "debit": "150.00", "credit": "0.00"},
            {"account_code": "3010", "debit": "0.00", "credit": "150.00"},
        ],
    }
    resp1 = await client.post("/api/v1/transactions", json=payload, headers=admin_headers)
    assert resp1.status_code in (200, 201), resp1.text
    data1 = resp1.json()

    resp2 = await client.post("/api/v1/transactions", json=payload, headers=admin_headers)
    assert resp2.status_code in (200, 201), resp2.text
    data2 = resp2.json()

    assert data1["id"] == data2["id"]
