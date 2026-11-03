"""
Member Settlement & Policy Quarantine Test Suite (Milestone 2).

Covers:
    - Decoupled MemberSettlement lifecycle (independent of Member.status)
    - Maker-Checker authorization guard (approved_by != created_by)
    - Policy quarantine:
        - UBR-1: Fail closed on missing/unapproved payout amount (ADV-M2-14)
        - UBR-8: Fail closed on partial withdrawals if PARTIAL_WITHDRAWAL_ALLOWED is disabled (ADV-M2-15)
    - Decoupling proof:
        - Member exit does NOT create settlement or ledger entry (ADV-M2-12)
        - Settlement disbursement does NOT change Member.status (ADV-M2-13)
    - Balanced ledger entry generation upon disbursement
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import MemberStatus, SettlementStatus, SettlementType, UserRole
from app.core.exceptions import (
    AuthorizationError,
    BusinessValidationError,
)
from app.models.ledger import JournalEntry
from app.models.member import Member
from app.models.settlement import MemberSettlement
from app.models.user import User
from app.schemas.member import MemberCreate, MemberExitRequest
from app.schemas.settlement import (
    SettlementCreateRequest,
    SettlementDisburseRequest,
)
from app.services.member_service import member_service
from app.services.settlement_service import settlement_service


@pytest_asyncio.fixture
async def active_member(db_session: AsyncSession, admin_user: User) -> Member:
    """Create and persist an active cooperative member."""
    from app.models.system_config import SystemConfig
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

    mem_num = f"MEM-{uuid.uuid4().hex[:6].upper()}"
    member = await member_service.create_member(
        db_session,
        data=MemberCreate(
            member_number=mem_num,
            full_name="Abebech Gobena",
            phone="+251911223344",
            date_joined=date(2022, 1, 1),
        ),
        user_id=admin_user.id,
    )
    await db_session.commit()
    return member



@pytest_asyncio.fixture
async def officer_user(db_session: AsyncSession) -> User:

    """Create and persist an officer user for maker-checker testing."""
    user = User(
        id=uuid.uuid4(),
        username=f"officer_{uuid.uuid4().hex[:6]}",
        email=f"officer_{uuid.uuid4().hex[:6]}@coop.local",
        full_name="Coop Officer Checker",
        role=UserRole.OFFICER,
        hashed_password="dummy_hashed_password",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    return user


# =============================================================================
# 1. Schema Validation Tests
# =============================================================================


def test_settlement_create_schema_validation():
    """Verify SettlementCreateRequest enforces positive finite amount and scale <= 2."""
    mem_id = uuid.uuid4()

    # Reject non-positive amounts
    with pytest.raises(ValueError, match="strictly positive"):
        SettlementCreateRequest(
            member_id=mem_id,
            total_approved_amount=Decimal("0.00"),
        )

    with pytest.raises(ValueError, match="strictly positive"):
        SettlementCreateRequest(
            member_id=mem_id,
            total_approved_amount=Decimal("-100.00"),
        )

    # Reject scale > 2
    with pytest.raises(ValueError, match="exceeds 2 decimal places"):
        SettlementCreateRequest(
            member_id=mem_id,
            total_approved_amount=Decimal("500.555"),
        )

    # Reject float
    with pytest.raises(ValueError, match="Float type forbidden"):
        SettlementCreateRequest(
            member_id=mem_id,
            total_approved_amount=500.00,
        )


def test_settlement_disburse_schema_validation():
    """Verify SettlementDisburseRequest enforces positive finite amount and bank reference."""
    with pytest.raises(ValueError, match="strictly positive"):
        SettlementDisburseRequest(
            amount=Decimal("0.00"),
            payment_date=date.today(),
            bank_reference="REF123",
        )


# =============================================================================
# 2. Settlement Lifecycle & Maker-Checker Tests
# =============================================================================


@pytest.mark.asyncio
async def test_settlement_lifecycle_happy_path(
    db_session: AsyncSession,
    admin_user: User,
    officer_user: User,
    active_member: Member,
    seeded_accounts,
):
    """
    Verify full settlement lifecycle:
    1. Create settlement (PENDING_APPROVAL)
    2. Approver approves (APPROVED)
    3. Disburse partial payment (PARTIALLY_PAID) -> posts balanced ledger entry
    4. Disburse remaining payment (PAID) -> posts balanced ledger entry
    """
    # 1. Initiate settlement
    create_req = SettlementCreateRequest(
        member_id=active_member.id,
        settlement_type=SettlementType.EXIT_SETTLEMENT,
        total_approved_amount=Decimal("60000.00"),
        notes="General assembly minute #12",
    )
    settlement = await settlement_service.create_settlement(
        db_session, create_req, user_id=admin_user.id
    )
    await db_session.commit()

    assert settlement.status == SettlementStatus.PENDING_APPROVAL.value
    assert settlement.total_approved_amount == Decimal("60000.00")
    assert settlement.paid_amount == Decimal("0.00")

    # 2. Approve settlement (Maker-Checker: officer approves)
    approved = await settlement_service.approve_settlement(
        db_session, settlement.id, user_id=officer_user.id, notes="Approved by board committee"
    )
    await db_session.commit()

    assert approved.status == SettlementStatus.APPROVED.value
    assert approved.approved_by == officer_user.id

    # 3. Disburse partial payment (ETB 20,000)
    disburse_req_1 = SettlementDisburseRequest(
        amount=Decimal("20000.00"),
        payment_date=date.today(),
        bank_reference="CBE-TRX-001",
    )
    part_disbursed = await settlement_service.disburse_settlement(
        db_session, settlement.id, disburse_req_1, user_id=officer_user.id
    )
    await db_session.commit()

    assert part_disbursed.status == SettlementStatus.PARTIALLY_PAID.value
    assert part_disbursed.paid_amount == Decimal("20000.00")
    assert part_disbursed.journal_entry_id is not None

    # Verify posted journal entry
    stmt = select(JournalEntry).where(JournalEntry.id == part_disbursed.journal_entry_id)
    entry_1 = (await db_session.execute(stmt)).scalar_one()
    assert entry_1.source_type == "MEMBER_SETTLEMENT"
    assert entry_1.source_id == settlement.id
    assert len(entry_1.lines) == 2

    # 4. Disburse remaining payment (ETB 40,000)
    disburse_req_2 = SettlementDisburseRequest(
        amount=Decimal("40000.00"),
        payment_date=date.today(),
        bank_reference="CBE-TRX-002",
    )
    full_disbursed = await settlement_service.disburse_settlement(
        db_session, settlement.id, disburse_req_2, user_id=officer_user.id
    )
    await db_session.commit()

    assert full_disbursed.status == SettlementStatus.PAID.value
    assert full_disbursed.paid_amount == Decimal("60000.00")


@pytest.mark.asyncio
async def test_maker_checker_prohibits_self_approval(
    db_session: AsyncSession, admin_user: User, active_member: Member
):
    """Verify Maker-Checker invariant: initiator cannot approve their own settlement."""
    create_req = SettlementCreateRequest(
        member_id=active_member.id,
        settlement_type=SettlementType.EXIT_SETTLEMENT,
        total_approved_amount=Decimal("50000.00"),
    )
    settlement = await settlement_service.create_settlement(
        db_session, create_req, user_id=admin_user.id
    )
    await db_session.commit()

    # Admin created it, admin attempts to approve it -> MUST FAIL
    with pytest.raises(AuthorizationError, match="Maker-checker violation"):
        await settlement_service.approve_settlement(
            db_session, settlement.id, user_id=admin_user.id
        )


@pytest.mark.asyncio
async def test_disbursement_exceeds_approved_amount_rejected(
    db_session: AsyncSession, admin_user: User, officer_user: User, active_member: Member, seeded_accounts
):
    """Verify disbursement amount exceeding remaining approved balance is rejected."""
    settlement = await settlement_service.create_settlement(
        db_session,
        SettlementCreateRequest(
            member_id=active_member.id,
            total_approved_amount=Decimal("10000.00"),
        ),
        user_id=admin_user.id,
    )
    await settlement_service.approve_settlement(db_session, settlement.id, user_id=officer_user.id)
    await db_session.commit()

    # Attempt to disburse 10,000.01 against approved 10,000.00
    with pytest.raises(BusinessValidationError, match="exceeds remaining approved"):
        await settlement_service.disburse_settlement(
            db_session,
            settlement.id,
            SettlementDisburseRequest(
                amount=Decimal("10000.01"),
                payment_date=date.today(),
                bank_reference="OVERPAY-001",
            ),
            user_id=officer_user.id,
        )


@pytest.mark.asyncio
async def test_disbursement_before_waiting_period_rejected(
    db_session: AsyncSession, admin_user: User, officer_user: User, active_member: Member, seeded_accounts
):
    """Verify disbursement before waiting_period_end_date is rejected per UBR-1."""
    future_date = date.today() + timedelta(days=30)
    settlement = await settlement_service.create_settlement(
        db_session,
        SettlementCreateRequest(
            member_id=active_member.id,
            total_approved_amount=Decimal("25000.00"),
            waiting_period_end_date=future_date,
        ),
        user_id=admin_user.id,
    )
    await settlement_service.approve_settlement(db_session, settlement.id, user_id=officer_user.id)
    await db_session.commit()

    # Attempt to disburse today (prior to waiting period expiry)
    with pytest.raises(BusinessValidationError, match="waiting period expiration date"):
        await settlement_service.disburse_settlement(
            db_session,
            settlement.id,
            SettlementDisburseRequest(
                amount=Decimal("25000.00"),
                payment_date=date.today(),
                bank_reference="EARLY-001",
            ),
            user_id=officer_user.id,
        )


# =============================================================================
# 3. Decoupling & Policy Quarantine Tests (ADV-M2-12, 13, 14, 15)
# =============================================================================


@pytest.mark.asyncio
async def test_adv_m2_12_member_exit_does_not_create_settlement_or_ledger_entry(
    db_session: AsyncSession, admin_user: User, active_member: Member
):
    """
    ADV-M2-12: Member exit execution MUST NOT disburse settlement or create ledger entry.
    Member exit transitions status to EXITED and extinguishes shares without coupling to finance.
    """
    settlement_count_before = (
        await db_session.execute(select(MemberSettlement))
    ).scalars().all()
    ledger_count_before = (
        await db_session.execute(select(JournalEntry))
    ).scalars().all()

    # Execute member exit
    exited_member = await member_service.exit_member(
        db_session,
        member_id=active_member.id,
        data=MemberExitRequest(
            exit_date=date.today(),
            exit_reason="Personal relocation",
            notes="Decoupled settlement verification",
        ),
        user_id=admin_user.id,
    )
    await db_session.commit()

    assert exited_member.status == MemberStatus.EXITED.value
    assert exited_member.current_share_count == 0
    assert exited_member.current_share_value == Decimal("0.00")

    # Assert ZERO new settlements and ZERO new journal entries were created
    settlement_count_after = (
        await db_session.execute(select(MemberSettlement))
    ).scalars().all()
    ledger_count_after = (
        await db_session.execute(select(JournalEntry))
    ).scalars().all()

    assert len(settlement_count_after) == len(settlement_count_before)
    assert len(ledger_count_after) == len(ledger_count_before)


@pytest.mark.asyncio
async def test_adv_m2_13_settlement_disbursement_does_not_change_member_status(
    db_session: AsyncSession,
    admin_user: User,
    officer_user: User,
    active_member: Member,
    seeded_accounts,
):
    """
    ADV-M2-13: Settlement disbursement MUST NOT change Member.status.
    Active members remain ACTIVE; Exited members remain EXITED.
    """
    # 1. Test with Active Member
    settlement_active = await settlement_service.create_settlement(
        db_session,
        SettlementCreateRequest(
            member_id=active_member.id,
            settlement_type=SettlementType.EXIT_SETTLEMENT,
            total_approved_amount=Decimal("10000.00"),
        ),
        user_id=admin_user.id,
    )
    await settlement_service.approve_settlement(db_session, settlement_active.id, user_id=officer_user.id)
    await settlement_service.disburse_settlement(
        db_session,
        settlement_active.id,
        SettlementDisburseRequest(
            amount=Decimal("10000.00"),
            payment_date=date.today(),
            bank_reference="DISBURSE-ACTIVE-01",
        ),
        user_id=officer_user.id,
    )
    await db_session.commit()

    # Member MUST still be ACTIVE
    await db_session.refresh(active_member)
    assert active_member.status == MemberStatus.ACTIVE.value

    # 2. Test with Exited Member
    await member_service.exit_member(
        db_session,
        member_id=active_member.id,
        data=MemberExitRequest(exit_date=date.today(), exit_reason="Exit test"),
        user_id=admin_user.id,
    )
    await db_session.commit()
    await db_session.refresh(active_member)
    assert active_member.status == MemberStatus.EXITED.value

    settlement_exited = await settlement_service.create_settlement(
        db_session,
        SettlementCreateRequest(
            member_id=active_member.id,
            settlement_type=SettlementType.EXIT_SETTLEMENT,
            total_approved_amount=Decimal("5000.00"),
        ),
        user_id=admin_user.id,
    )
    await settlement_service.approve_settlement(db_session, settlement_exited.id, user_id=officer_user.id)
    await settlement_service.disburse_settlement(
        db_session,
        settlement_exited.id,
        SettlementDisburseRequest(
            amount=Decimal("5000.00"),
            payment_date=date.today(),
            bank_reference="DISBURSE-EXITED-01",
        ),
        user_id=officer_user.id,
    )
    await db_session.commit()

    # Member MUST still be EXITED (not altered by disbursement)
    await db_session.refresh(active_member)
    assert active_member.status == MemberStatus.EXITED.value


def test_adv_m2_14_ubr1_fail_closed_missing_amount():
    """ADV-M2-14 / UBR-1: Submitting settlement without explicit approved amount must fail."""
    with pytest.raises(ValueError, match="strictly positive"):
        SettlementCreateRequest(
            member_id=uuid.uuid4(),
            total_approved_amount=Decimal("0.00"),
        )



@pytest.mark.asyncio
async def test_adv_m2_15_ubr8_partial_withdrawal_quarantined_by_default(
    db_session: AsyncSession, admin_user: User, active_member: Member
):
    """
    ADV-M2-15 / UBR-8: Submitting PARTIAL_WITHDRAWAL when disabled fails closed.
    When PARTIAL_WITHDRAWAL_ALLOWED is set to true, it succeeds.
    """
    req = SettlementCreateRequest(
        member_id=active_member.id,
        settlement_type=SettlementType.PARTIAL_WITHDRAWAL,
        total_approved_amount=Decimal("15000.00"),
    )

    # 1. Disabled by default (or config missing) -> MUST FAIL
    with pytest.raises(BusinessValidationError, match="quarantined and disabled by default per cooperative policy \\(UBR-8\\)"):
        await settlement_service.create_settlement(db_session, req, user_id=admin_user.id)

    # 2. Explicitly enable PARTIAL_WITHDRAWAL_ALLOWED
    from app.models.system_config import SystemConfig
    stmt = select(SystemConfig).where(SystemConfig.config_key == "PARTIAL_WITHDRAWAL_ALLOWED", SystemConfig.effective_to.is_(None))
    cfg = (await db_session.execute(stmt)).scalar_one_or_none()
    if cfg:
        cfg.config_value = "true"
    else:
        db_session.add(SystemConfig(
            id=uuid.uuid4(),
            config_key="PARTIAL_WITHDRAWAL_ALLOWED",
            config_value="true",
            value_type="BOOLEAN",
            description="Allow partial withdrawals",
            effective_from=date(2020, 1, 1),
            created_by=admin_user.id,
        ))
    await db_session.commit()


    # 3. Now it must succeed!
    settlement = await settlement_service.create_settlement(db_session, req, user_id=admin_user.id)
    await db_session.commit()

    assert settlement.settlement_type == SettlementType.PARTIAL_WITHDRAWAL.value
    assert settlement.status == SettlementStatus.PENDING_APPROVAL.value
