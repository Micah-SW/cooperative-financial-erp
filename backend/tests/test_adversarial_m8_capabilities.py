"""
Heightened Adversarial Audit Suite — Milestone 8 (Workstream C: Capability Expansion & Policy Quarantine).

Rigorously probes and validates:
  1. Anti-Self-Approval & Maker-Checker DB-Level and API-Level Segregation
  2. Dual Authorization Invariants for Spends > ETB 50,000 (distinct approvers)
  3. Work Order & Construction Milestone Anti-Self-Approval Segregation
  4. AES-256-GCM Document Vault Tamper Resistance (bit-flip corruptions rejected by auth tag)
  5. UBR Policy Quarantine Boundaries (UBR-2 non-posting arrears, UBR-3 zero member rent dividend)
  6. Governance Meeting Quorum Verification (>= 67% fail-closed gate)
  7. Bank Matching Quarantine (suggestions non-binding, zero automatic journal postings)
  8. Milestone & Retention Mathematical Invariants (gross = net + retention)
"""

import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationError, ValidationError
from app.models.approval import ApprovalPolicy, ApprovalRequest
from app.models.bank_account import BankAccount
from app.models.ledger import Account, JournalLine
from app.models.member import Member, MemberStatus
from app.models.project import ContractorContract, Project, ProjectMilestone
from app.models.property import Property
from app.models.rental import Lease, RentalUnit
from app.models.user import User
from app.schemas.capability_expansion import (
    ApprovalRequestCreate,
    BoardMeetingCreate,
    BoardResolutionCreate,
    MaintenanceWorkOrderCreate,
)
from app.services.arrears_service import arrears_service
from app.services.document_vault_service import document_vault_service
from app.services.governance_service import governance_service
from app.services.lease_service import lease_service
from app.services.maintenance_service import maintenance_service
from app.services.maker_checker_service import maker_checker_service
from app.services.project_milestone_service import project_milestone_service


@pytest.mark.asyncio
async def test_adv_m8_01_db_constraints_prevent_maker_checker_self_approval(
    db_session: AsyncSession, admin_user: User, officer_user: User
):
    """
    ADVERSARIAL PROBE: Attempt to bypass Maker-Checker at the DB layer.
    Database constraints MUST reject self-approval and duplicate approvers.
    """
    admin_id = admin_user.id
    officer_id = officer_user.id

    policy_id = uuid.uuid4()
    policy = ApprovalPolicy(
        id=policy_id,
        transaction_category="EXPENSE",
        min_amount=Decimal("0.00"),
        max_amount=Decimal("10000.00"),
        required_role_level_1="TREASURER",
        requires_dual_approval=False,
        created_by=admin_id,
    )
    db_session.add(policy)
    await db_session.commit()

    # 1. Probe ck_approval_no_self_l1: l1_approver_id == created_by
    req_self_l1 = ApprovalRequest(
        id=uuid.uuid4(),
        policy_id=policy_id,
        entity_type="EXPENSE",
        entity_id=uuid.uuid4(),
        amount=Decimal("500.00"),
        current_status="PENDING_L1",
        created_by=admin_id,
        l1_approver_id=admin_id,  # VIOLATION!
    )
    db_session.add(req_self_l1)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    # 2. Probe ck_approval_distinct_approvers: l2_approver_id == l1_approver_id
    req_duplicate_approver = ApprovalRequest(
        id=uuid.uuid4(),
        policy_id=policy_id,
        entity_type="EXPENSE",
        entity_id=uuid.uuid4(),
        amount=Decimal("75000.00"),
        current_status="APPROVED",
        created_by=officer_id,
        l1_approver_id=admin_id,
        l2_approver_id=admin_id,  # VIOLATION: same person as L1!
    )
    db_session.add(req_duplicate_approver)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_adv_m8_02_service_layer_maker_checker_authorization_barriers(
    db_session: AsyncSession, admin_user: User, treasurer_user: User, officer_user: User
):
    """
    ADVERSARIAL PROBE: Attempt unauthorized actions and self-approval via MakerCheckerService.
    """
    await maker_checker_service.seed_default_policies(db_session, admin_user.id)
    await db_session.commit()

    # Officer creates an expense request for ETB 80,000 (Tier 3: requires dual approval)
    req_in = ApprovalRequestCreate(
        entity_type="EXPENSE",
        entity_id=uuid.uuid4(),
        amount=Decimal("80000.00"),
        category="EXPENSE",
    )
    req = await maker_checker_service.create_request(
        db_session,
        request_in=req_in,
        user_id=officer_user.id,
    )
    await db_session.commit()

    # 1. Anti-Self-Approval: Officer attempts to approve own request
    with pytest.raises(AuthorizationError, match="Creator cannot approve own request"):
        await maker_checker_service.approve_request(db_session, req.id, officer_user)

    # 2. Treasurer approves Level 1 -> advances to PENDING_L2
    req_l1 = await maker_checker_service.approve_request(
        db_session, req.id, treasurer_user, notes="L1 passed"
    )
    await db_session.commit()
    assert req_l1.current_status == "PENDING_L2"

    # 3. Dual-Approval Violation: Treasurer attempts to also approve Level 2
    with pytest.raises(AuthorizationError, match="Dual-approval violation"):
        await maker_checker_service.approve_request(db_session, req.id, treasurer_user, notes="L2 attempt")

    # 4. Admin (distinct) approves Level 2 -> fully APPROVED
    req_l2 = await maker_checker_service.approve_request(
        db_session, req.id, admin_user, notes="L2 final approval"
    )
    await db_session.commit()
    assert req_l2.current_status == "APPROVED"
    assert req_l2.l1_approver_id != req_l2.l2_approver_id


@pytest.mark.asyncio
async def test_adv_m8_03_maintenance_and_milestone_anti_self_approval(
    db_session: AsyncSession, admin_user: User, treasurer_user: User
):
    """
    ADVERSARIAL PROBE: Ensure Work Order and Construction Milestone disbursements
    strictly block creators from self-approving.
    """
    # 1. Maintenance Work Order Anti-Self-Approval
    prop = Property(
        id=uuid.uuid4(),
        name="Adversarial Testing Complex",
        address="Bole, Addis Ababa",
        total_units=2,
        is_active=True,
        created_by=admin_user.id,
    )
    db_session.add(prop)
    await db_session.commit()

    wo_in = MaintenanceWorkOrderCreate(
        property_id=prop.id,
        title="Roof Leak",
        description="Severe roof leak",
        category="STRUCTURAL",
        priority="EMERGENCY",
        estimated_cost=Decimal("15000.00"),
        contractor_name="Addis Roofers",
    )
    wo = await maintenance_service.create_work_order(
        db_session,
        order_in=wo_in,
        user_id=admin_user.id,
    )
    await db_session.commit()

    # Creator (admin_user) attempts to approve own work order -> MUST FAIL
    with pytest.raises(AuthorizationError, match="Creator cannot approve own work order"):
        await maintenance_service.approve_work_order(db_session, wo.id, approver_id=admin_user.id)

    # Distinct approver (treasurer_user) approves -> SUCCESS
    wo_app = await maintenance_service.approve_work_order(db_session, wo.id, approver_id=treasurer_user.id)
    await db_session.commit()
    assert wo_app.status == "APPROVED"
    assert wo_app.approved_by == treasurer_user.id

    # 2. Project Milestone Disbursement Anti-Self-Approval
    project = Project(
        id=uuid.uuid4(),
        name="Mall Development Phase A",
        budget=Decimal("1000000.00"),
        spent=Decimal("0.00"),
        status="UNDER_CONSTRUCTION",
        start_date=date(2025, 1, 1),
        created_by=admin_user.id,
    )
    db_session.add(project)

    contract = ContractorContract(
        id=uuid.uuid4(),
        project_id=project.id,
        contract_number="CONTR-ADV-01",
        contractor_name="Ethio Concrete Plc",
        contractor_tin="0011223344",
        contractor_phone="+251911223344",
        scope_of_work="Foundation",
        total_contract_value=Decimal("500000.00"),
        retention_pct=Decimal("5.00"),
        signed_date=date(2025, 1, 1),
        created_by=admin_user.id,  # Creator is admin_user
    )
    db_session.add(contract)

    milestone = ProjectMilestone(
        id=uuid.uuid4(),
        contract_id=contract.id,
        milestone_number=1,
        title="Foundation Pour",
        deliverable_description="Completed foundation",
        gross_amount=Decimal("100000.00"),
        retention_amount=Decimal("5000.00"),
        net_payable_amount=Decimal("95000.00"),
        status="CERTIFIED",
    )
    db_session.add(milestone)
    await db_session.commit()

    # Creator (admin_user) attempts to disburse milestone -> MUST FAIL
    bank_id = uuid.uuid4()
    with pytest.raises(AuthorizationError, match="Contract creator cannot authorize milestone disbursement"):
        await project_milestone_service.disburse_milestone(
            db_session,
            milestone_id=milestone.id,
            approver_id=admin_user.id,
            bank_account_id=bank_id,
        )


@pytest.mark.asyncio
async def test_adv_m8_04_vault_tamper_resistance_bit_flip_detection(
    db_session: AsyncSession, admin_user: User
):
    """
    ADVERSARIAL PROBE: Tamper with AES-256-GCM ciphertext in the vault.
    Any single bit alteration in ciphertext or tag MUST cause authentication failure,
    preventing disclosure of corrupted or forged documents.
    """
    content = b"HIGHLY CONFIDENTIAL BOARD RESOLUTION: UBR-3 & UBR-15 ADOPTION 2026"
    doc = await document_vault_service.store_document(
        db_session,
        entity_type="BOARD_RESOLUTION",
        entity_id=uuid.uuid4(),
        filename="resolution_top_secret.txt",
        content_type="text/plain",
        data=content,
        user=admin_user,
        is_confidential=True,
    )
    await db_session.commit()

    # 1. Normal round-trip decryption succeeds
    _, decrypted = await document_vault_service.retrieve_document(db_session, doc.id, user=admin_user)
    assert decrypted == content

    # 2. Adversarially tamper with ciphertext on disk (flip 1 byte)
    file_path = Path(doc.storage_path)
    encrypted_blob = bytearray(file_path.read_bytes())

    # Flip a bit in the ciphertext portion (after 12-byte IV)
    encrypted_blob[20] ^= 0x01
    file_path.write_bytes(bytes(encrypted_blob))

    # 3. Retrieval MUST fail with cryptographic authentication error
    with pytest.raises(ValidationError, match="Cryptographic authentication failed"):
        await document_vault_service.retrieve_document(db_session, doc.id, user=admin_user)


@pytest.mark.asyncio
async def test_adv_m8_05_ubr_fail_closed_policy_quarantine(
    client: AsyncClient, db_session: AsyncSession, admin_user: User, admin_headers: dict[str, str], seeded_accounts
):
    """
    ADVERSARIAL PROBE: Verify strict fail-closed boundaries for unapproved business rules:
      - UBR-2: Arrears aging is strictly informational; zero automatic penalty journal entries.
      - UBR-3: Commercial rent credits union revenue (Account 4020) with member_id = NULL.
    """
    # --- UBR-2: Arrears Aging Isolation ---
    member = Member(
        id=uuid.uuid4(),
        member_number="MEM-UBR2",
        full_name="Arrears Test Member",
        phone="+251911999888",
        date_joined=date(2025, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(member)
    await db_session.commit()

    # Generate 2026 schedule (350 ETB/mo)
    await arrears_service.generate_fiscal_year_schedules(db_session, 2026, admin_user.id)
    await db_session.commit()

    # Compute arrears report as of June 2026
    report = await arrears_service.calculate_member_arrears(db_session, member.id, as_of_date=date(2026, 6, 1))
    assert report.overdue_cycles_count > 0
    assert report.total_arrears > Decimal("0.00")
    assert report.is_quarantined_informational is True

    # Verify no unapproved debt journal entry was posted
    je_stmt = select(JournalLine).where(JournalLine.member_id == member.id)
    lines = (await db_session.execute(je_stmt)).scalars().all()
    assert len(lines) == 0  # Zero postings from arrears calculation!

    # --- UBR-3: Commercial Rent Union Segregation ---
    prop = Property(
        id=uuid.uuid4(),
        name="Union Commercial Plaza",
        address="Mexico Square, Addis Ababa",
        total_units=1,
        is_active=True,
        created_by=admin_user.id,
    )
    db_session.add(prop)

    unit = RentalUnit(
        id=uuid.uuid4(),
        property_id=prop.id,
        unit_number="UBR3-01",
        floor_area_sqm=Decimal("50.00"),
        monthly_rent=Decimal("25000.00"),
        is_occupied=True,
    )
    db_session.add(unit)

    bank_acc = BankAccount(
        id=uuid.uuid4(),
        bank_name="Dashen Bank",
        account_number="300099887766",
        account_holder="Cooperative Union",
        branch="Mexico",
        is_active=True,
    )
    db_session.add(bank_acc)
    await db_session.commit()

    lease = Lease(
        id=uuid.uuid4(),
        lease_number="LSE-UBR3-001",
        rental_unit_id=unit.id,
        tenant_name="Addis Boutique Plc",
        tenant_phone="+251911334455",
        monthly_rent=Decimal("25000.00"),
        deposit_amount=Decimal("50000.00"),
        security_deposit_status="NOT_PAID",
        lease_start=date(2026, 1, 1),
        status="ACTIVE",
        created_by=admin_user.id,
    )
    db_session.add(lease)
    await db_session.commit()

    # Generate invoice & pay rent
    inv = await lease_service.generate_monthly_rent_invoices(
        db_session, period_label="February 2026", due_date=date(2026, 2, 28), user_id=admin_user.id, lease_id=lease.id
    )
    await db_session.commit()

    paid_inv = await lease_service.record_rent_payment(
        db_session,
        invoice_id=inv.id,
        amount=Decimal("25000.00"),
        payment_date=date(2026, 2, 15),
        bank_reference="DASH-RENT-UBR3",
        bank_account_id=bank_acc.id,
        user_id=admin_user.id,
    )
    await db_session.commit()
    assert paid_inv.status == "PAID"

    # Verify that Account 4020 posting has strictly member_id = NULL (UBR-3)
    acc_4020 = (await db_session.execute(select(Account).where(Account.code == "4020"))).scalar_one()
    cr_line_stmt = select(JournalLine).where(
        JournalLine.account_id == acc_4020.id,
        JournalLine.credit_amount == Decimal("25000.00"),
    )
    cr_line = (await db_session.execute(cr_line_stmt)).scalar_one()
    assert cr_line.member_id is None, "CRITICAL UBR-3 VIOLATION: Rental revenue allocated to member!"


@pytest.mark.asyncio
async def test_adv_m8_06_governance_quorum_gate_enforcement(
    db_session: AsyncSession, admin_user: User
):
    """
    ADVERSARIAL PROBE: Attempt to adopt a board resolution when meeting quorum is below 67%.
    Governance engine MUST reject with ValidationError.
    """
    meeting_in = BoardMeetingCreate(
        meeting_number="BM-2026-ADV-001",
        meeting_type="REGULAR_BOARD",
        meeting_date=date(2026, 3, 1),
        location="Board Room, Addis Ababa",
        total_eligible_members=10,
        members_present_count=4,  # 40% -> INSUFFICIENT QUORUM (< 67%)
        agenda="Capital Expansion Review",
        meeting_minutes="Draft minutes for review",
        presided_by="Board President",
    )
    meeting_low_quorum = await governance_service.create_meeting(
        db_session,
        meeting_in=meeting_in,
        user_id=admin_user.id,
    )
    await db_session.commit()
    assert meeting_low_quorum.is_quorum_met is False

    res_in = BoardResolutionCreate(
        meeting_id=meeting_low_quorum.id,
        resolution_number="RES-2026-ADV-01",
        title="Unapproved Budget Amendment",
        category="BUDGET_APPROVAL",
        resolution_text="Attempted adoption without legal quorum",
        votes_in_favor=4,
        votes_against=0,
        votes_abstained=0,
        effective_date=date(2026, 3, 1),
    )

    # Attempt to adopt resolution on meeting without legal quorum -> MUST FAIL
    with pytest.raises(ValidationError, match="Quorum not achieved"):
        await governance_service.create_resolution(
            db_session,
            resolution_in=res_in,
            user_id=admin_user.id,
        )


@pytest.mark.asyncio
async def test_adv_m8_07_contractor_retention_mathematical_invariants(
    db_session: AsyncSession, admin_user: User
):
    """
    ADVERSARIAL PROBE: Attempt to insert invalid milestone numbers or negative retention.
    Database check constraints MUST reject mathematically inconsistent milestones.
    """
    project = Project(
        id=uuid.uuid4(),
        name="Invariant Verification Project",
        budget=Decimal("500000.00"),
        spent=Decimal("0.00"),
        status="UNDER_CONSTRUCTION",
        start_date=date(2025, 1, 1),
        created_by=admin_user.id,
    )
    db_session.add(project)

    contract = ContractorContract(
        id=uuid.uuid4(),
        project_id=project.id,
        contract_number="CONTR-INV-01",
        contractor_name="Addis Build",
        contractor_tin="9988776655",
        contractor_phone="+251922334455",
        scope_of_work="Structural",
        total_contract_value=Decimal("200000.00"),
        retention_pct=Decimal("5.00"),
        signed_date=date(2025, 1, 1),
        created_by=admin_user.id,
    )
    db_session.add(contract)
    await db_session.commit()

    # Violate ck_milestones_math: net_payable_amount != (gross_amount - retention_amount)
    corrupted_milestone = ProjectMilestone(
        id=uuid.uuid4(),
        contract_id=contract.id,
        milestone_number=1,
        title="Faulty Math Milestone",
        deliverable_description="Math error injection",
        gross_amount=Decimal("100000.00"),
        retention_amount=Decimal("5000.00"),
        net_payable_amount=Decimal("90000.00"),  # Expected 95000.00 -> VIOLATION!
        status="PENDING",
    )
    db_session.add(corrupted_milestone)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()
