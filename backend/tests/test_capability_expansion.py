"""
Comprehensive Test Suite for Milestone 8 Capability Expansion Modules & Policy Quarantine.

Covers:
  1. Member Self-Service Portal & Digital Profile & KYC
  2. Contribution Scheduling, Arrears Monitoring & Cryptographic Digital Receipts
  3. Advanced Bank Statement Ingestion, Heuristic Matching & Split Reconciliation
  4. Commercial Property Leases, Security Deposits (2030), Rent Invoices & Maintenance
  5. Capital Project Phases, Contractor Milestones & Retention Accounting (2040)
  6. Multi-Level Maker-Checker Policies, Dual Approvals (> 50,000), and Anti-Self-Approval
  7. Board Governance Meetings, Quorum Verification (>= 67%), and Encrypted Document Vault (AES-256-GCM)
  8. Advanced Financial Intelligence: Comparative Variance, Cash Flow (1010), Fund Matrix, and TB Equilibrium
  9. Strict UBR Policy Quarantine (UBR-1 through UBR-18)
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import MemberStatus, UserRole
from app.core.security import create_access_token, hash_password
from app.models.bank_account import BankAccount
from app.models.contribution import Contribution
from app.models.fund import Fund
from app.models.member import Member
from app.models.project import Project
from app.models.property import Property
from app.models.rental import RentalUnit
from app.models.share import Share
from app.models.user import User
from app.services.maker_checker_service import maker_checker_service


@pytest.fixture
def auth_headers():
    def _headers(user: User) -> dict[str, str]:
        role_str = user.role.value if hasattr(user.role, "value") else str(user.role)
        token = create_access_token({"sub": str(user.id), "username": user.username, "role": role_str})
        return {"Authorization": f"Bearer {token}"}
    return _headers


@pytest.mark.asyncio
async def test_module1_portal_and_kyc_and_passbook(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
    seeded_accounts,
):
    """Test Member Self-Service Portal profile, KYC submission, verification, and digital passbook."""
    # 1. Create a member
    member = Member(
        id=uuid.uuid4(),
        member_number="MEM-0001",
        full_name="Abebech Gobena",
        phone="+251911223344",
        email="abebech@coop.local",
        date_joined=date(2025, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(member)

    # Add 12 shares
    share = Share(
        id=uuid.uuid4(),
        member_id=member.id,
        share_count=12,
        value_per_share=Decimal("5000.00"),
        total_value=Decimal("60000.00"),
        effective_date=date(2025, 1, 1),
        created_by=admin_user.id,
    )
    db_session.add(share)

    # 2. Create a user linked to this member
    user = User(
        id=uuid.uuid4(),
        username="abebech_member",
        email="abebech@coop.local",
        hashed_password=hash_password("password123"),
        full_name="Abebech Gobena",
        role=UserRole.MEMBER,
        is_active=True,
        member_id=member.id,
    )
    db_session.add(user)
    await db_session.commit()

    member_token = create_access_token({"sub": str(user.id), "username": user.username, "role": "MEMBER"})
    member_headers = {"Authorization": f"Bearer {member_token}"}

    # 3. GET /portal/me
    resp = await client.get("/api/v1/portal/me", headers=member_headers)
    assert resp.status_code == 200
    profile = resp.json()
    assert profile["member_number"] == "MEM-0001"
    assert profile["share_count"] == 12
    assert profile["kyc"] is None

    # 4. PUT /portal/kyc
    kyc_payload = {
        "id_type": "NATIONAL_ID",
        "id_number": "NID-12345678",
        "emergency_contact_name": "Tirunesh Dibaba",
        "emergency_contact_phone": "+251922334455",
        "emergency_contact_relationship": "Sister",
        "payout_bank_name": "Commercial Bank of Ethiopia",
        "payout_account_number": "1000123456789",
        "payout_account_holder": "Abebech Gobena",
    }
    resp = await client.put("/api/v1/portal/kyc", json=kyc_payload, headers=member_headers)
    assert resp.status_code == 200
    kyc_data = resp.json()
    assert kyc_data["verification_status"] == "PENDING"
    assert kyc_data["id_number"] == "NID-12345678"

    # 5. Admin verifies KYC: POST /portal/kyc/{member_id}/verify
    resp = await client.post(
        f"/api/v1/portal/kyc/{member.id}/verify",
        json={"verification_status": "VERIFIED", "verification_notes": "Kebele ID cross-checked"},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["verification_status"] == "VERIFIED"

    from app.services.controls import today
    from datetime import timedelta
    from app.api.v1.reviews import sources
    past = str(today()-timedelta(days=1))
    soon = str(today()+timedelta(days=5))
    for extra in [dict(id_issue_date=soon), dict(id_expiry_date=past)]:
        res = await client.put("/api/v1/portal/kyc",json=dict(kyc_payload,**extra),headers=member_headers)
        assert res.status_code == 422, res.text
    for extra in [dict(id_expiry_date=soon), {}]:
        res = await client.put("/api/v1/portal/kyc",json=dict(kyc_payload,**extra),headers=member_headers)
        assert res.json()["id_expiry_date"] == soon and res.json()["verification_status"]=="PENDING"
    res = await client.post(f"/api/v1/portal/kyc/{member.id}/verify",
                            json={"verification_status":"VERIFIED"},headers=admin_headers)
    assert res.status_code == 200, res.text
    profile = await client.get("/api/v1/portal/me", headers=member_headers)
    assert profile.json()["kyc"]["renewal_status"] == "Renewal due"
    tasks = await sources(db_session,str(today())[:7])
    assert any(key.startswith("identity/") and key.endswith(soon) for key in tasks)
    # 6. GET /portal/passbook
    resp = await client.get("/api/v1/portal/passbook", headers=member_headers)
    assert resp.status_code == 200
    pb = resp.json()
    assert pb["member_number"] == "MEM-0001"
    assert isinstance(pb["entries"], list)


@pytest.mark.asyncio
async def test_module2_contribution_scheduling_and_arrears_and_receipts(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
    seeded_accounts,
):
    """Test 12-month schedule generation, informational arrears calculation, and cryptographic receipts."""
    # 1. Generate schedules for 2026: POST /schedules/generate
    resp = await client.post("/api/v1/schedules/generate", json={"fiscal_year": 2026}, headers=admin_headers)
    assert resp.status_code == 201
    schedules = resp.json()
    assert len(schedules) == 12
    assert schedules[0]["equity_amount"] == "300.00"
    assert schedules[0]["operating_amount"] == "50.00"
    assert schedules[0]["total_amount"] == "350.00"

    # 2. List schedules: GET /schedules
    resp = await client.get("/api/v1/schedules?fiscal_year=2026", headers=admin_headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 12

    # 3. Create a member joined in 2025 who missed recent cycles
    member = Member(
        id=uuid.uuid4(),
        member_number="MEM-0002",
        full_name="Derartu Tulu",
        phone="+251911998877",
        date_joined=date(2025, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(member)
    await db_session.commit()

    # 4. Check arrears: GET /schedules/arrears/member/{member_id}
    resp = await client.get(f"/api/v1/schedules/arrears/member/{member.id}", headers=admin_headers)
    assert resp.status_code == 200
    arrears = resp.json()
    assert arrears["member_number"] == "MEM-0002"
    assert arrears["is_quarantined_informational"] is True
    # UBR-2: No penalties, late fees, or fines assessed
    assert "penalties" not in arrears

    # 5. Cooperative wide arrears: GET /schedules/arrears
    resp = await client.get("/api/v1/schedules/arrears", headers=admin_headers)
    assert resp.status_code == 200
    summary = resp.json()
    assert summary["total_members_in_arrears"] >= 1

    # 6. Record and verify a contribution, then generate cryptographic receipt
    contrib = Contribution(
        id=uuid.uuid4(),
        member_id=member.id,
        contribution_date=date(2026, 1, 15),
        member_amount=Decimal("300.00"),
        operating_amount=Decimal("50.00"),
        total_amount=Decimal("350.00"),
        bank_reference="CBE-TX-99001",
        period_label="January 2026",
        status="RECORDED",
        created_by=admin_user.id,
    )
    db_session.add(contrib)
    await db_session.commit()

    verify = await client.post(f"/api/v1/contributions/{contrib.id}/verify",json={},headers=admin_headers)
    assert verify.status_code==200,verify.text
    assert verify.json()["journal_entry_id"] and verify.json()["receipt_number"]

    # Issue receipt: POST /receipts/contribution/{id}/generate
    resp = await client.post(f"/api/v1/receipts/contribution/{contrib.id}/generate", headers=admin_headers)
    assert resp.status_code == 201
    rec = resp.json()
    assert rec["receipt_number"].startswith("REC-202601-")
    assert rec["receipt_hash"] is not None
    assert len(rec["receipt_hash"]) == 64  # SHA-256 hex string
    assert rec["qr_payload"] is not None

    # Public verification: GET /receipts/verify/{receipt_number}
    resp = await client.get(f"/api/v1/receipts/verify/{rec['receipt_number']}")
    assert resp.status_code == 200
    verify_res = resp.json()
    assert verify_res["is_valid"] is True
    assert verify_res["status"] == "VERIFIED"
    receipt=rec["receipt_number"]
    reversal=await client.post(f"/api/v1/contributions/{contrib.id}/reverse",headers=admin_headers,
                               json={"reason":"SIM duplicate review"})
    assert reversal.status_code==200,reversal.text
    revoked=(await client.get(f"/api/v1/receipts/verify/{receipt}")).json()
    assert not revoked["is_valid"] and revoked["status"]=="REVERSED"



@pytest.mark.asyncio
async def test_module3_bank_statement_ingestion_and_heuristic_matching(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
):
    """Test bank CSV ingestion, deduplication, 5-tier matching, and split reconciliation."""
    # 1. Create a bank account
    bank_acc = BankAccount(
        id=uuid.uuid4(),
        bank_name="Commercial Bank of Ethiopia",
        account_number="1000998877665",
        account_holder="Cooperative Central",
        branch="Addis Ababa Central",
        is_active=True,
    )
    db_session.add(bank_acc)

    member = Member(
        id=uuid.uuid4(),
        member_number="MEM-0003",
        full_name="Fatuma Roba",
        phone="+251912345678",
        date_joined=date(2025, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(member)
    await db_session.commit()

    # 2. Ingest CSV: POST /bank/batches/upload
    csv_content = (
        "date,reference,narrative,amount,balance\n"
        "2026-02-01,CBE-REF-001,MEM-0003 Monthly Contribution,350.00,100350.00\n"
        "2026-02-02,CBE-REF-002,Rent Shop 101,15000.00,115350.00\n"
        "2026-02-03,CBE-REF-003,Unidentified deposit,700.00,116050.00\n"
    )
    files = {"file": ("statement_cbe.csv", csv_content.encode("utf-8"), "text/csv")}
    data = {"bank_account_id": str(bank_acc.id)}
    resp = await client.post("/api/v1/bank/batches/upload", data=data, files=files, headers=admin_headers)
    assert resp.status_code == 201
    batch = resp.json()
    assert batch["total_lines"] == 3
    assert batch["file_format"] == "CSV"

    # Deduplication test: re-uploading the same file must be rejected
    files2 = {"file": ("statement_cbe.csv", csv_content.encode("utf-8"), "text/csv")}
    resp2 = await client.post("/api/v1/bank/batches/upload", data=data, files=files2, headers=admin_headers)
    assert resp2.status_code in (400, 422)

    # 3. Run matching engine: POST /bank/batches/{id}/match
    resp = await client.post(f"/api/v1/bank/batches/{batch['id']}/match", headers=admin_headers)
    assert resp.status_code == 200
    suggestions = resp.json()
    assert len(suggestions) >= 1
    # Check that MEM-0003 was matched via Tier 2 (Member Number in Narrative)
    tier2_matches = [s for s in suggestions if s["match_rule_applied"] == "TIER_2_MEMBER_NUMBER"]
    assert len(tier2_matches) == 1
    assert tier2_matches[0]["suggested_entity_id"] == str(member.id)

    # 4. Split reconciliation on a statement line: POST /bank/lines/{line_id}/split
    line_id = suggestions[0]["line_id"]
    line_amt = Decimal(str(suggestions[0]["amount"]))
    split_1 = Decimal("300.00")
    split_2 = line_amt - split_1

    split_payload = {
        "splits": [
            {
                "split_index": 1,
                "amount": str(split_1),
                "target_type": "MEMBER_CONTRIBUTION",
                "target_entity_id": str(member.id),
                "period_label": "January 2026",
            },
            {
                "split_index": 2,
                "amount": str(split_2),
                "target_type": "OPERATING_INCOME",
                "notes": "Remainder",
            },
        ]
    }
    resp = await client.post(f"/api/v1/bank/lines/{line_id}/split", json=split_payload, headers=admin_headers)
    assert resp.status_code == 200
    splits = resp.json()
    assert len(splits) == 2


@pytest.mark.asyncio
async def test_module4_commercial_property_leases_and_maintenance(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
    seeded_accounts,
):
    """Test commercial leases, security deposits (Account 2030), rent payments (Account 4020, UBR-3), and work orders."""
    # 1. Create property, rental unit, and bank account
    prop = Property(
        id=uuid.uuid4(),
        name="Cooperative Commercial Center",
        address="Bole Road, Addis Ababa",
        total_units=10,
        is_active=True,
        created_by=admin_user.id,
    )
    db_session.add(prop)

    unit = RentalUnit(
        id=uuid.uuid4(),
        property_id=prop.id,
        unit_number="G-01",
        floor_area_sqm=Decimal("45.00"),
        monthly_rent=Decimal("20000.00"),
        is_occupied=False,
    )
    db_session.add(unit)

    bank_acc = BankAccount(
        id=uuid.uuid4(),
        bank_name="Awash Bank",
        account_number="200011223344",
        account_holder="Cooperative Awash",
        branch="Bole",
        is_active=True,
    )
    db_session.add(bank_acc)
    await db_session.commit()

    # 2. Create Lease: POST /leases
    lease_payload = {
        "rental_unit_id": str(unit.id),
        "tenant_name": "Tigist Coffee Roasters",
        "tenant_phone": "+251911445566",
        "tenant_email": "tigist@coffee.et",
        "monthly_rent": "20000.00",
        "deposit_amount": "40000.00",
        "lease_start": date(2026, 1, 1).isoformat(),
        "annual_escalation_pct": "5.00",
    }
    resp = await client.post("/api/v1/leases", json=lease_payload, headers=admin_headers)
    assert resp.status_code == 201
    lease = resp.json()
    assert lease["tenant_name"] == "Tigist Coffee Roasters"
    assert lease["security_deposit_status"] == "NOT_PAID"

    # 3. Record Security Deposit: POST /leases/{id}/security-deposit
    # Posts Dr 1010 Bank, Cr 2030 Tenant Deposit Liability
    dep_payload = {
        "bank_account_id": str(bank_acc.id),
        "payment_date": date(2026, 1, 5).isoformat(),
        "bank_reference": "AWASH-DEP-001",
    }
    resp = await client.post(f"/api/v1/leases/{lease['id']}/security-deposit", json=dep_payload, headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["security_deposit_status"] == "HELD"

    # 4. Generate rent invoice: POST /leases/{id}/invoices/generate
    resp = await client.post(
        f"/api/v1/leases/{lease['id']}/invoices/generate?period_label=January%202026&due_date=2026-01-31",
        headers=admin_headers,
    )
    assert resp.status_code == 201
    invoice = resp.json()
    assert invoice["rent_amount"] == "20000.00"
    assert invoice["status"] == "ISSUED"

    # 5. Pay rent invoice: POST /leases/invoices/{id}/pay
    # UBR-3 Compliance: Credits Account 4020 (Union Rental Income) with member_id = NULL
    pay_payload = {
        "amount": "20000.00",
        "payment_date": date(2026, 1, 10).isoformat(),
        "bank_reference": "AWASH-RENT-001",
        "bank_account_id": str(bank_acc.id),
    }
    resp = await client.post(f"/api/v1/leases/invoices/{invoice['id']}/pay", json=pay_payload, headers=admin_headers)
    assert resp.status_code == 200
    paid_inv = resp.json()
    assert paid_inv["status"] == "PAID"
    assert paid_inv["paid_amount"] == "20000.00"

    # 6. Create Maintenance Work Order: POST /maintenance
    wo_payload = {
        "property_id": str(prop.id),
        "rental_unit_id": str(unit.id),
        "title": "Fix water line leakage",
        "description": "Repair plumbing connection in shop G-01",
        "category": "PLUMBING",
        "priority": "HIGH",
        "estimated_cost": "2500.00",
        "contractor_name": "Addis Plumbing Services",
    }
    resp = await client.post("/api/v1/maintenance", json=wo_payload, headers=admin_headers)
    assert resp.status_code == 201
    wo = resp.json()
    assert wo["status"] == "REPORTED"

    # 7. Approve Work Order: POST /maintenance/{id}/approve (Distinct approver per Maker-Checker)
    approver = User(
        id=uuid.uuid4(),
        username="treasurer_maint",
        email="treasurer_maint@coop.local",
        hashed_password=hash_password("password123"),
        full_name="Treasurer Approver",
        role=UserRole.TREASURER,
        is_active=True,
    )
    db_session.add(approver)
    await db_session.commit()
    approver_token = create_access_token({"sub": str(approver.id), "username": approver.username, "role": "TREASURER"})
    approver_headers = {"Authorization": f"Bearer {approver_token}"}

    resp = await client.post(f"/api/v1/maintenance/{wo['id']}/approve", headers=approver_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "APPROVED"

    # 8. Complete Work Order: POST /maintenance/{id}/complete
    # Posts Dr 5010 Operating Expense, Cr 1010 Bank
    comp_payload = {
        "actual_cost": "2400.00",
        "bank_account_id": str(bank_acc.id),
        "notes": "Work inspected and verified",
    }
    resp = await client.post(f"/api/v1/maintenance/{wo['id']}/complete", json=comp_payload, headers=approver_headers)
    assert resp.status_code == 200
    comp_wo = resp.json()
    assert comp_wo["status"] == "COMPLETED"
    assert comp_wo["actual_cost"] == "2400.00"
    assert comp_wo["expense_id"] is not None


@pytest.mark.asyncio
async def test_module5_capital_projects_milestones_and_retention(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    treasurer_user: User,
    admin_headers: dict[str, str],
    auth_headers,
    seeded_accounts,
):
    """Test capital construction phases, milestones, retention withholding (2040), and release."""
    # 1. Create project, fund, and bank account
    project = Project(
        id=uuid.uuid4(),
        name="Women's Cooperative Commercial Mall",
        description="5-story commercial development in Addis Ababa",
        budget=Decimal("5000000.00"),
        spent=Decimal("0.00"),
        status="UNDER_CONSTRUCTION",
        start_date=date(2025, 1, 1),
        created_by=admin_user.id,
    )
    db_session.add(project)

    # Project-specific fund
    fund = Fund(
        id=uuid.uuid4(),
        name="Mall Project Fund",
        fund_type="PROJECT",
        description="Ring-fenced mall capital construction fund",
        current_balance=Decimal("2000000.00"),
        is_active=True,
    )
    db_session.add(fund)
    project.fund_id = fund.id

    bank_acc = BankAccount(
        id=uuid.uuid4(),
        bank_name="CBE Construction Account",
        account_number="1000887766554",
        account_holder="Cooperative CBE Mall",
        branch="Finfinnee",
        is_active=True,
    )
    db_session.add(bank_acc)
    await db_session.commit()

    # 2. Create Phase: POST /projects/{id}/phases
    phase_payload = {
        "phase_number": 1,
        "name": "Substructure & Foundation",
        "description": "Deep excavation and reinforced concrete pad footings",
        "budget": "1500000.00",
        "start_date": date(2025, 1, 15).isoformat(),
    }
    resp = await client.post(f"/api/v1/projects/{project.id}/phases", json=phase_payload, headers=admin_headers)
    assert resp.status_code == 201
    phase = resp.json()
    assert phase["phase_number"] == 1

    # 3. Register Contractor Contract: POST /projects/{id}/contracts
    contract_payload = {
        "contract_number": "CONTR-2025-01",
        "contractor_name": "Midroc Construction Plc",
        "contractor_tin": "0011223344",
        "contractor_phone": "+251911001122",
        "scope_of_work": "Full foundation and structural concrete work",
        "total_contract_value": "1200000.00",
        "retention_pct": "5.00",
        "signed_date": date(2025, 1, 10).isoformat(),
        "phase_id": phase["id"],
    }
    resp = await client.post(f"/api/v1/projects/{project.id}/contracts", json=contract_payload, headers=admin_headers)
    assert resp.status_code == 201
    contract = resp.json()
    assert contract["retention_pct"] == "5.00"

    # 4. Create Milestone: POST /projects/contracts/{id}/milestones
    # Gross: 100,000; Retention (5%): 5,000; Net: 95,000
    milestone_payload = {
        "milestone_number": 1,
        "title": "Excavation and foundation concrete pour",
        "deliverable_description": "Complete foundation slab inspected by structural engineer",
        "gross_amount": "100000.00",
    }
    resp = await client.post(f"/api/v1/projects/contracts/{contract['id']}/milestones", json=milestone_payload, headers=admin_headers)
    assert resp.status_code == 201
    milestone = resp.json()
    assert milestone["gross_amount"] == "100000.00"
    assert milestone["retention_amount"] == "5000.00"
    assert milestone["net_payable_amount"] == "95000.00"
    assert milestone["status"] == "PENDING"

    # 5. Certify Milestone: POST /projects/milestones/{id}/certify
    cert_payload = {
        "engineer_certificate_ref": "ENG-CERT-2025-014",
        "certified_by": "Eng. Solomon Hailu, PE",
    }
    resp = await client.post(f"/api/v1/projects/milestones/{milestone['id']}/certify", json=cert_payload, headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "CERTIFIED"

    # 6. Disburse Milestone: POST /projects/milestones/{id}/disburse
    # Double-entry:
    #   Dr 1050 Mall Asset (Gross 100,000)
    #   Cr 2040 Retention Payable (5,000)
    #   Cr 1010 Bank (Net 95,000)
    # Distinct approver per Maker-Checker rule: contract creator cannot authorize disbursement
    treasurer_headers = auth_headers(treasurer_user)

    disb_payload = {"bank_account_id": str(bank_acc.id)}
    resp = await client.post(f"/api/v1/projects/milestones/{milestone['id']}/disburse", json=disb_payload, headers=treasurer_headers)
    assert resp.status_code == 200
    disbursed = resp.json()
    assert disbursed["status"] == "DISBURSED"

    # 7. List retentions: GET /projects/retentions
    resp = await client.get("/api/v1/projects/retentions", headers=admin_headers)
    assert resp.status_code == 200
    retentions = resp.json()
    assert len(retentions) == 1
    assert retentions[0]["retention_amount"] == "5000.00"
    assert retentions[0]["status"] == "HELD"

    # 8. Release Retention: POST /projects/retentions/{id}/release
    # Double-entry: Dr 2040 Retention Payable, Cr 1010 Bank
    rel_payload = {"bank_account_id": str(bank_acc.id), "notes": "Defect liability period expired successfully"}
    resp = await client.post(f"/api/v1/projects/retentions/{retentions[0]['id']}/release", json=rel_payload, headers=treasurer_headers)
    assert resp.status_code == 422
    assert fund.current_balance == Decimal("1905000.00")
    from app.models.project import ContractorRetention
    saved = await db_session.get(ContractorRetention, uuid.UUID(retentions[0]["id"]))
    saved.release_due_date = date(2025, 1, 1)
    await db_session.commit()
    resp = await client.post(f"/api/v1/projects/retentions/{saved.id}/release", json=rel_payload, headers=treasurer_headers)
    assert fund.current_balance == Decimal("1900000.00")
    assert resp.status_code == 200
    assert resp.json()["status"] == "RELEASED"


@pytest.mark.asyncio
async def test_module6_maker_checker_tiered_policies_and_dual_approval(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    treasurer_user: User,
    officer_user: User,
    admin_headers: dict[str, str],
    auth_headers,
):
    """Test tiered policies, dual authorization on > 50,000 ETB, and strict self-approval prevention."""
    # 1. Seed default policies
    policies = await maker_checker_service.seed_default_policies(db_session, admin_user.id)
    await db_session.commit()
    assert len(policies) == 12  # 4 categories * 3 tiers

    # 2. Test Tier 1 request: <= 10,000 ETB (Created by Officer)
    officer_headers = auth_headers(officer_user)
    treasurer_headers = auth_headers(treasurer_user)

    req_payload = {
        "entity_type": "EXPENSE",
        "entity_id": str(uuid.uuid4()),
        "amount": "5000.00",
        "category": "EXPENSE",
    }
    resp = await client.post("/api/v1/approvals/requests", json=req_payload, headers=officer_headers)
    assert resp.status_code == 201
    req1 = resp.json()
    assert req1["current_status"] == "PENDING_L1"

    # Anti-Self-Approval: Officer tries to approve their own request -> 403 Forbidden
    resp_self = await client.post(
        f"/api/v1/approvals/requests/{req1['id']}/approve",
        json={"notes": "Self approval attempt"},
        headers=officer_headers,
    )
    assert resp_self.status_code == 403
    assert "Creator cannot approve own request" in str(resp_self.json()["detail"])

    # Treasurer approves Tier 1 request -> APPROVED (single sign-off sufficient)
    resp_app = await client.post(
        f"/api/v1/approvals/requests/{req1['id']}/approve",
        json={"notes": "Approved by treasurer"},
        headers=treasurer_headers,
    )
    assert resp_app.status_code == 200
    assert resp_app.json()["current_status"] == "APPROVED"

    # 3. Test Tier 3 request: > 50,000 ETB (Dual Approval Strictly Mandatory)
    req_payload_t3 = {
        "entity_type": "CONTRACT_MILESTONE",
        "entity_id": str(uuid.uuid4()),
        "amount": "75000.00",
        "category": "CONTRACT_MILESTONE",
    }
    resp = await client.post("/api/v1/approvals/requests", json=req_payload_t3, headers=officer_headers)
    assert resp.status_code == 201
    req3 = resp.json()
    assert req3["current_status"] == "PENDING_L1"

    # Level 1 approval by Treasurer -> moves to PENDING_L2
    resp_l1 = await client.post(
        f"/api/v1/approvals/requests/{req3['id']}/approve",
        json={"notes": "L1 review passed"},
        headers=treasurer_headers,
    )
    assert resp_l1.status_code == 200
    assert resp_l1.json()["current_status"] == "PENDING_L2"

    # Invariant: Level 1 approver cannot also approve Level 2
    resp_dup = await client.post(
        f"/api/v1/approvals/requests/{req3['id']}/approve",
        json={"notes": "L2 duplicate attempt"},
        headers=treasurer_headers,
    )
    assert resp_dup.status_code == 403
    assert "Level 2 approver must be distinct from Level 1" in str(resp_dup.json()["detail"])

    # Level 2 approval by Admin -> APPROVED
    resp_l2 = await client.post(
        f"/api/v1/approvals/requests/{req3['id']}/approve",
        json={"notes": "L2 final sign-off authorized"},
        headers=admin_headers,
    )
    assert resp_l2.status_code == 200
    assert resp_l2.json()["current_status"] == "APPROVED"


@pytest.mark.asyncio
async def test_module7_governance_meetings_quorum_and_encrypted_vault(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    member_user: User,
    admin_headers: dict[str, str],
    auth_headers,
):
    """Test board meetings with quorum calculation (>=67%), voting resolutions, and AES-256-GCM vault."""
    # 1. Create Board Meeting with Quorum Met: POST /governance/meetings
    # 150 eligible members, 110 present -> 73.33% >= 67% -> quorum met
    meeting_payload = {
        "meeting_number": "BM-2026-001",
        "meeting_date": date(2026, 2, 1).isoformat(),
        "meeting_type": "REGULAR_BOARD",
        "location": "Cooperative Headquarters, Addis Ababa",
        "total_eligible_members": 150,
        "members_present_count": 110,
        "agenda": "Review of commercial shop leases and mall capital progress",
        "meeting_minutes": "Quorum verified. Financial reports reviewed.",
        "presided_by": "W/ro Aster Bedane, Board Chairwoman",
    }
    resp = await client.post("/api/v1/governance/meetings", json=meeting_payload, headers=admin_headers)
    assert resp.status_code == 201
    meeting = resp.json()
    assert meeting["is_quorum_met"] is True
    assert Decimal(meeting["quorum_percentage"]) >= Decimal("67.00")
    assert meeting["status"] == "DRAFT"

    # Approve and publish meeting
    resp = await client.post(f"/api/v1/governance/meetings/{meeting['id']}/approve", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "APPROVED"

    resp = await client.post(f"/api/v1/governance/meetings/{meeting['id']}/publish", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "PUBLISHED"

    # 2. Adopt Board Resolution: POST /governance/resolutions
    res_payload = {
        "meeting_id": meeting["id"],
        "resolution_number": "RES-2026-001",
        "title": "Approval of Phase 1 Mall Construction Disbursement",
        "category": "CAPITAL_PROJECT",
        "resolution_text": "Resolved that the cooperative authorizes Phase 1 contractor payment.",
        "votes_in_favor": 105,
        "votes_against": 3,
        "votes_abstained": 2,
        "effective_date": date(2026, 2, 2).isoformat(),
        "signatories": [{"name": "Aster Bedane", "title": "Chairwoman"}],
    }
    resp = await client.post("/api/v1/governance/resolutions", json=res_payload, headers=admin_headers)
    assert resp.status_code == 201
    res = resp.json()
    assert res["status"] == "ADOPTED"

    # 3. Encrypted Document Vault: Upload Board Minutes PDF with AES-256-GCM
    plaintext_data = b"%PDF-1.4 Official Board Meeting Minutes 2026-001 with signed seal"
    files = {"file": ("minutes_2026_001.pdf", plaintext_data, "application/pdf")}
    data = {
        "entity_type": "BOARD_RESOLUTION",
        "entity_id": res["id"],
        "is_confidential": "true",
    }
    resp = await client.post("/api/v1/vault/upload", data=data, files=files, headers=admin_headers)
    assert resp.status_code == 201
    doc = resp.json()
    assert doc["encryption_algorithm"] == "AES-256-GCM"
    assert doc["file_size_bytes"] == len(plaintext_data)
    assert doc["sha256_checksum"] is not None

    # 4. Decrypt and Download Document: GET /vault/{id}/download
    resp_dl = await client.get(f"/api/v1/vault/{doc['id']}/download", headers=admin_headers)
    assert resp_dl.status_code == 200
    assert resp_dl.content == plaintext_data  # Exact round-trip decryption match!

    # 5. RBAC Authorization: A regular member cannot download confidential board resolutions
    member_headers = auth_headers(member_user)
    resp_unauth = await client.get(f"/api/v1/vault/{doc['id']}/download", headers=member_headers)
    assert resp_unauth.status_code == 403


@pytest.mark.asyncio
async def test_module8_advanced_financial_reporting(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
    seeded_accounts,
):
    """Test comparative multi-period variances, cash flow statement, fund matrix, and TB equilibrium."""
    # 1. Real-time Trial Balance Equilibrium: GET /reports/advanced/equilibrium
    resp = await client.get("/api/v1/reports/advanced/equilibrium", headers=admin_headers)
    assert resp.status_code == 200
    eq = resp.json()
    assert eq["is_balanced"] is True
    assert eq["total_debits"] == eq["total_credits"]
    assert eq["balance_sheet_equation_holds"] is True
    assert eq["ledger_health_score"] == "100.00"

    # 2. Comparative Multi-Period Report: GET /reports/advanced/comparative
    params = {
        "period_a_start": "2026-01-01",
        "period_a_end": "2026-01-31",
        "period_b_start": "2025-12-01",
        "period_b_end": "2025-12-31",
    }
    resp = await client.get("/api/v1/reports/advanced/comparative", params=params, headers=admin_headers)
    assert resp.status_code == 200
    comp = resp.json()
    assert "items" in comp
    assert len(comp["items"]) >= 10
    assert any(item["account_code"] == "1010" for item in comp["items"])

    # 3. Direct-Method Cash Flow Statement: GET /reports/advanced/cash-flow
    params_cf = {
        "start_date": "2026-01-01",
        "end_date": "2026-01-31",
    }
    resp = await client.get("/api/v1/reports/advanced/cash-flow", params=params_cf, headers=admin_headers)
    assert resp.status_code == 200
    cf = resp.json()
    assert "operating_activities" in cf
    assert "investing_activities" in cf
    assert "financing_activities" in cf
    assert cf["is_reconciled"] is True

    # 4. Restricted Fund Summary Matrix: GET /reports/advanced/fund-summary
    # Seed 5 canonical funds
    canonical_funds = [
        Fund(
            id=uuid.uuid4(),
            name="Member Equity Fund",
            fund_type="MEMBER_EQUITY",
            description="Ring-fenced member capital & equity share reserve",
            current_balance=Decimal("500000.00"),
            is_active=True,
        ),
        Fund(
            id=uuid.uuid4(),
            name="Operating Fund",
            fund_type="OPERATING",
            description="General cooperative operating cash flow fund",
            current_balance=Decimal("200000.00"),
            is_active=True,
        ),
        Fund(
            id=uuid.uuid4(),
            name="Capital Project Fund",
            fund_type="PROJECT",
            description="Dedicated commercial development & mall fund",
            current_balance=Decimal("1500000.00"),
            is_active=True,
        ),
        Fund(
            id=uuid.uuid4(),
            name="Rental Income Fund",
            fund_type="RENTAL_INCOME",
            description="Ring-fenced commercial property lease income fund",
            current_balance=Decimal("300000.00"),
            is_active=True,
        ),
        Fund(
            id=uuid.uuid4(),
            name="Emergency Reserve Fund",
            fund_type="RESERVE",
            description="Statutory legal and contingency reserve fund",
            current_balance=Decimal("100000.00"),
            is_active=True,
        ),
    ]
    for f in canonical_funds:
        db_session.add(f)
    await db_session.commit()

    resp = await client.get("/api/v1/reports/advanced/fund-summary", headers=admin_headers)
    assert resp.status_code == 200
    matrix = resp.json()
    assert len(matrix["rows"]) == 5
    fund_types = {r["fund_type"] for r in matrix["rows"]}
    assert fund_types == {"MEMBER_EQUITY", "OPERATING", "PROJECT", "RENTAL_INCOME", "RESERVE"}
