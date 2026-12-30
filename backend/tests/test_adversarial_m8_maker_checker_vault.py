"""
Empirical Adversarial Verification Suite — Milestone 8 (Workstream C: Maker-Checker & Vault).

Adversarial Stress Probes:
  1. Maker-Checker Segregation & Anti-Self-Approval across all financial workflows:
     - /api/v1/approvals/requests/{id}/approve (creator cannot approve own request)
     - /api/v1/approvals/requests/{id}/reject (creator cannot reject own request as reviewer)
     - /api/v1/maintenance/{id}/approve (creator cannot approve own work order)
     - /api/v1/projects/milestones/{id}/disburse (contract creator cannot authorize disbursement)
  2. Dual-Authorization Threshold (UBR-13):
     - Spends <= ETB 50,000 require single approver
     - Spends > ETB 50,000 strictly require 2 distinct approvers (L1 + L2)
     - Single approver cannot complete disbursement alone
     - Same approver cannot sign off on both Level 1 and Level 2
  3. Role Authorization & State Transition Constraints:
     - Unauthorized roles (MEMBER, CASHIER, VIEWER) cannot approve financial requests
     - Terminal states (APPROVED, REJECTED) reject repeated approvals
  4. Document Vault Authenticated Encryption Robustness (AES-256-GCM):
     - 96-bit random IV (12 bytes) and 128-bit authentication tag (16 bytes)
     - Ciphertext bit-flip tampering triggers cryptographic authentication failure
     - Authentication tag bit-flip tampering triggers authentication failure
     - Payload truncation (< 28 bytes) triggers corrupted payload failure
     - Bad-key decryption triggers cryptographic failure
     - SHA-256 plaintext integrity checksum mismatch detection
     - Strict RBAC boundaries on confidential documents
"""

import hashlib
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ValidationError
from app.models.bank_account import BankAccount
from app.models.document_vault import DocumentVault
from app.models.fund import Fund
from app.models.member import Member, MemberStatus
from app.models.project import Project, ProjectPhase
from app.models.property import Property
from app.models.user import User
from app.services.document_vault_service import document_vault_service
from app.services.maker_checker_service import maker_checker_service

# ==============================================================================
# 1. Maker-Checker Segregation & Anti-Self-Approval Probes
# ==============================================================================

@pytest.mark.asyncio
async def test_adv_approvals_api_anti_self_approval(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    officer_user: User,
    treasurer_user: User,
    admin_headers: dict[str, str],
    officer_headers: dict[str, str],
    treasurer_headers: dict[str, str],
):
    """
    ADVERSARIAL PROBE: Attempt self-approval and self-rejection on /api/v1/approvals/requests.
    MUST be rejected with HTTP 403 Forbidden.
    """
    await maker_checker_service.seed_default_policies(db_session, admin_user.id)
    await db_session.commit()

    # 1. Officer creates an expense approval request
    req_payload_officer = {
        "entity_type": "EXPENSE",
        "entity_id": str(uuid.uuid4()),
        "amount": "8500.00",
        "category": "EXPENSE",
    }
    resp = await client.post("/api/v1/approvals/requests", json=req_payload_officer, headers=officer_headers)
    assert resp.status_code == 201, f"Expected 201 Created, got {resp.status_code}: {resp.text}"
    req_officer = resp.json()
    assert req_officer["current_status"] == "PENDING_L1"

    # Officer attempts self-approval -> MUST FAIL (403)
    resp_self_officer = await client.post(
        f"/api/v1/approvals/requests/{req_officer['id']}/approve",
        json={"notes": "Adversarial self-approval by creator"},
        headers=officer_headers,
    )
    assert resp_self_officer.status_code == 403, (
        f"Expected 403 Forbidden for self-approval, got {resp_self_officer.status_code}: {resp_self_officer.text}"
    )
    assert "Creator cannot approve own request" in resp_self_officer.text

    # Officer attempts self-rejection as reviewer -> MUST FAIL (403)
    resp_reject_self = await client.post(
        f"/api/v1/approvals/requests/{req_officer['id']}/reject",
        json={"rejection_reason": "Adversarial self-rejection attempt"},
        headers=officer_headers,
    )
    assert resp_reject_self.status_code == 403, (
        f"Expected 403 Forbidden for self-rejection, got {resp_reject_self.status_code}: {resp_reject_self.text}"
    )
    assert "Creator cannot reject own request" in resp_reject_self.text

    # 2. Admin creates an approval request
    req_payload_admin = {
        "entity_type": "SETTLEMENT",
        "entity_id": str(uuid.uuid4()),
        "amount": "12000.00",
        "category": "SETTLEMENT",
    }
    resp = await client.post("/api/v1/approvals/requests", json=req_payload_admin, headers=admin_headers)
    assert resp.status_code == 201
    req_admin = resp.json()

    # Admin attempts self-approval -> Even Admin MUST BE BLOCKED (403)
    resp_self_admin = await client.post(
        f"/api/v1/approvals/requests/{req_admin['id']}/approve",
        json={"notes": "Admin self-approval attempt"},
        headers=admin_headers,
    )
    assert resp_self_admin.status_code == 403
    assert "Creator cannot approve own request" in resp_self_admin.text

    # Legitimate non-creator (Treasurer) approves -> 200 OK
    resp_legit = await client.post(
        f"/api/v1/approvals/requests/{req_admin['id']}/approve",
        json={"notes": "Legitimate approval by treasurer"},
        headers=treasurer_headers,
    )
    assert resp_legit.status_code == 200
    assert resp_legit.json()["current_status"] == "APPROVED"


@pytest.mark.asyncio
async def test_adv_maintenance_api_anti_self_approval(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    treasurer_user: User,
    admin_headers: dict[str, str],
    treasurer_headers: dict[str, str],
):
    """
    ADVERSARIAL PROBE: Attempt self-approval on /api/v1/maintenance/{order_id}/approve.
    Work order creator MUST NOT be permitted to approve their own order.
    """
    prop = Property(
        id=uuid.uuid4(),
        name="Adversarial Test Plaza",
        address="Bole Road, Addis Ababa",
        total_units=4,
        is_active=True,
        created_by=admin_user.id,
    )
    db_session.add(prop)
    await db_session.commit()

    # Admin creates a maintenance work order
    wo_payload = {
        "property_id": str(prop.id),
        "title": "HVAC System Failure",
        "description": "Commercial HVAC breakdown requiring immediate repair",
        "category": "HVAC",
        "priority": "EMERGENCY",
        "estimated_cost": "25000.00",
        "contractor_name": "Ethio HVAC Engineering",
    }
    resp = await client.post("/api/v1/maintenance", json=wo_payload, headers=admin_headers)
    assert resp.status_code == 201
    wo = resp.json()
    assert wo["status"] == "REPORTED"

    # Creator (Admin) attempts to approve own work order -> MUST FAIL (403)
    resp_self = await client.post(f"/api/v1/maintenance/{wo['id']}/approve", headers=admin_headers)
    assert resp_self.status_code == 403, (
        f"Expected 403 for maintenance self-approval, got {resp_self.status_code}: {resp_self.text}"
    )
    assert "Creator cannot approve own work order" in resp_self.text

    # Distinct approver (Treasurer) approves -> 200 OK
    resp_app = await client.post(f"/api/v1/maintenance/{wo['id']}/approve", headers=treasurer_headers)
    assert resp_app.status_code == 200
    assert resp_app.json()["status"] == "APPROVED"


@pytest.mark.asyncio
async def test_adv_milestone_disburse_api_anti_self_approval(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    treasurer_user: User,
    admin_headers: dict[str, str],
    treasurer_headers: dict[str, str],
    seeded_accounts,
):
    """
    ADVERSARIAL PROBE: Attempt self-authorization on /api/v1/projects/milestones/{id}/disburse.
    Contract creator MUST NOT be permitted to authorize capital milestone disbursements.
    """
    # 1. Setup Capital Project and Mall Fund
    mall_fund_id = uuid.UUID("10000000-0000-0000-0000-000000000003")
    f_stmt = select(Fund).where(Fund.id == mall_fund_id)
    mall_fund = (await db_session.execute(f_stmt)).scalar_one_or_none()
    if not mall_fund:
        mall_fund = Fund(
            id=mall_fund_id,
            name="Mall Construction Restricted Capital Fund",
            fund_type="PROJECT",
            description="Restricted Capital Project Fund for Mall Construction",
            current_balance=Decimal("10000000.00"),
            is_active=True,
        )
        db_session.add(mall_fund)
        await db_session.commit()
    else:
        mall_fund.current_balance = Decimal("10000000.00")
        await db_session.commit()

    project = Project(
        fund_id=mall_fund_id,
        id=uuid.uuid4(),
        name="Mall Tower Construction",
        budget=Decimal("5000000.00"),
        spent=Decimal("0.00"),
        status="UNDER_CONSTRUCTION",
        start_date=date(2025, 1, 1),
        created_by=admin_user.id,
    )
    db_session.add(project)

    bank_acc = BankAccount(
        id=uuid.uuid4(),
        bank_name="Commercial Bank of Ethiopia",
        account_number="1000293847561",
        account_holder="Cooperative Project Escrow",
        branch="Finfinne",
        is_active=True,
    )
    db_session.add(bank_acc)
    await db_session.commit()

    phase = ProjectPhase(
        id=uuid.uuid4(),
        project_id=project.id,
        phase_number=1,
        name="Substructure Excavation",
        budget=Decimal("1500000.00"),
        start_date=date(2025, 1, 1),
    )
    db_session.add(phase)
    await db_session.commit()

    # 2. Contractor contract created by Admin
    contract_payload = {
        "contract_number": f"CONTR-ADV-{uuid.uuid4().hex[:6].upper()}",
        "contractor_name": "National Geotechnical Engineering",
        "contractor_tin": "1234567890",
        "contractor_phone": "+251911223344",
        "scope_of_work": "Deep excavation and shoring",
        "total_contract_value": "800000.00",
        "retention_pct": "5.00",
        "signed_date": date(2025, 1, 1).isoformat(),
        "phase_id": str(phase.id),
    }
    resp = await client.post(f"/api/v1/projects/{project.id}/contracts", json=contract_payload, headers=admin_headers)
    assert resp.status_code == 201
    contract = resp.json()

    # 3. Create and certify milestone
    milestone_payload = {
        "milestone_number": 1,
        "title": "Excavation to -12m depth",
        "deliverable_description": "Excavation and foundation shoring verified by site engineer",
        "gross_amount": "80000.00",
    }
    resp = await client.post(f"/api/v1/projects/contracts/{contract['id']}/milestones", json=milestone_payload, headers=admin_headers)
    assert resp.status_code == 201
    milestone = resp.json()

    cert_payload = {
        "engineer_certificate_ref": "ENG-CERT-ADV-001",
        "certified_by": "Eng. Dawit Tadesse, Lead Structural",
    }
    resp = await client.post(f"/api/v1/projects/milestones/{milestone['id']}/certify", json=cert_payload, headers=admin_headers)
    assert resp.status_code == 200

    # 4. Anti-Self-Approval: Contract creator (Admin) attempts disbursement -> MUST FAIL (403)
    disb_payload = {"bank_account_id": str(bank_acc.id)}
    resp_disb_self = await client.post(
        f"/api/v1/projects/milestones/{milestone['id']}/disburse",
        json=disb_payload,
        headers=admin_headers,
    )
    assert resp_disb_self.status_code == 403, (
        f"Expected 403 Forbidden for contract creator disbursement, got {resp_disb_self.status_code}: {resp_disb_self.text}"
    )
    assert "Contract creator cannot authorize milestone disbursement" in resp_disb_self.text

    # Distinct approver (Treasurer) authorizes disbursement -> 200 OK
    resp_disb_legit = await client.post(
        f"/api/v1/projects/milestones/{milestone['id']}/disburse",
        json=disb_payload,
        headers=treasurer_headers,
    )
    assert resp_disb_legit.status_code == 200
    assert resp_disb_legit.json()["status"] == "DISBURSED"


# ==============================================================================
# 2. Dual-Authorization Threshold (UBR-13) & State Machine Probes
# ==============================================================================

@pytest.mark.asyncio
async def test_adv_dual_authorization_threshold_over_50k(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    treasurer_user: User,
    officer_user: User,
    cashier_user: User,
    admin_headers: dict[str, str],
    treasurer_headers: dict[str, str],
    officer_headers: dict[str, str],
    cashier_headers: dict[str, str],
):
    """
    ADVERSARIAL PROBE: Validate dual-authorization enforcement for spends > ETB 50,000 (UBR-13).
      - Spends <= ETB 50,000 require single approver -> reaches APPROVED immediately.
      - Spends > ETB 50,000 require 2 distinct approvers (L1 + L2).
      - Single approver attempting to complete disbursement alone fails.
      - Same user attempting Level 2 approval is strictly rejected.
    """
    await maker_checker_service.seed_default_policies(db_session, admin_user.id)
    await db_session.commit()

    # Case A: Spend <= ETB 50,000 (Tier 2: single approval sufficient)
    req_t2_payload = {
        "entity_type": "EXPENSE",
        "entity_id": str(uuid.uuid4()),
        "amount": "45000.00",
        "category": "EXPENSE",
    }
    resp = await client.post("/api/v1/approvals/requests", json=req_t2_payload, headers=officer_headers)
    assert resp.status_code == 201
    req_t2 = resp.json()

    resp_t2_app = await client.post(
        f"/api/v1/approvals/requests/{req_t2['id']}/approve",
        json={"notes": "Tier 2 single sign-off"},
        headers=treasurer_headers,
    )
    assert resp_t2_app.status_code == 200
    assert resp_t2_app.json()["current_status"] == "APPROVED"

    # Case B: Spend > ETB 50,000 (Tier 3: dual approval mandatory)
    req_t3_payload = {
        "entity_type": "EXPENSE",
        "entity_id": str(uuid.uuid4()),
        "amount": "95000.00",
        "category": "EXPENSE",
    }
    resp = await client.post("/api/v1/approvals/requests", json=req_t3_payload, headers=officer_headers)
    assert resp.status_code == 201
    req_t3 = resp.json()
    assert req_t3["current_status"] == "PENDING_L1"

    # 1. Level 1 approval by Treasurer -> advances to PENDING_L2 (NOT APPROVED!)
    resp_l1 = await client.post(
        f"/api/v1/approvals/requests/{req_t3['id']}/approve",
        json={"notes": "L1 financial verification complete"},
        headers=treasurer_headers,
    )
    assert resp_l1.status_code == 200
    req_t3_l1 = resp_l1.json()
    assert req_t3_l1["current_status"] == "PENDING_L2", (
        f"Spend > ETB 50,000 must NOT reach APPROVED on single sign-off! Got {req_t3_l1['current_status']}"
    )

    # 2. Invariant: Single approver alone attempting to complete approval (same Treasurer tries L2) -> MUST FAIL (403)
    resp_l2_same_user = await client.post(
        f"/api/v1/approvals/requests/{req_t3['id']}/approve",
        json={"notes": "Same user attempting Level 2 approval"},
        headers=treasurer_headers,
    )
    assert resp_l2_same_user.status_code == 403
    assert "Dual-approval violation: Level 2 approver must be distinct from Level 1" in resp_l2_same_user.text

    # 3. Unauthorized role (Officer) attempting Level 2 approval -> MUST FAIL (403)
    resp_l2_unauth_role = await client.post(
        f"/api/v1/approvals/requests/{req_t3['id']}/approve",
        json={"notes": "Officer attempting Level 2 executive sign-off"},
        headers=officer_headers,
    )
    assert resp_l2_unauth_role.status_code == 403

    # 4. Distinct authorized role (Admin) approves Level 2 -> reaches APPROVED
    resp_l2_legit = await client.post(
        f"/api/v1/approvals/requests/{req_t3['id']}/approve",
        json={"notes": "Admin Level 2 authorization confirmed"},
        headers=admin_headers,
    )
    assert resp_l2_legit.status_code == 200
    req_t3_final = resp_l2_legit.json()
    assert req_t3_final["current_status"] == "APPROVED"
    assert req_t3_final["l1_approver_id"] != req_t3_final["l2_approver_id"]


@pytest.mark.asyncio
async def test_adv_maker_checker_role_authorization_and_invalid_states(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    treasurer_user: User,
    officer_user: User,
    member_user: User,
    admin_headers: dict[str, str],
    treasurer_headers: dict[str, str],
    officer_headers: dict[str, str],
    member_headers: dict[str, str],
):
    """
    ADVERSARIAL PROBE: Probe RBAC bypasses and illegal state machine mutations on approvals.
      - Member role attempting to approve/reject -> 403 Forbidden.
      - Approving an already APPROVED request -> 422 Unprocessable Content.
      - Approving a REJECTED request -> 422 Unprocessable Content.
      - Approving a non-existent request -> 404 Not Found.
    """
    await maker_checker_service.seed_default_policies(db_session, admin_user.id)
    await db_session.commit()

    # Create request
    req_payload = {
        "entity_type": "EXPENSE",
        "entity_id": str(uuid.uuid4()),
        "amount": "5000.00",
        "category": "EXPENSE",
    }
    resp = await client.post("/api/v1/approvals/requests", json=req_payload, headers=officer_headers)
    assert resp.status_code == 201
    req = resp.json()

    # 1. Non-privileged Member role attempts approval -> 403
    resp_member = await client.post(
        f"/api/v1/approvals/requests/{req['id']}/approve",
        json={"notes": "Member bypass attempt"},
        headers=member_headers,
    )
    assert resp_member.status_code == 403

    # 2. Legitimate Treasurer approves -> APPROVED
    resp_app = await client.post(
        f"/api/v1/approvals/requests/{req['id']}/approve",
        json={"notes": "Treasurer approval"},
        headers=treasurer_headers,
    )
    assert resp_app.status_code == 200
    assert resp_app.json()["current_status"] == "APPROVED"

    # 3. Repeated approval on already APPROVED request -> MUST FAIL (422)
    resp_reapp = await client.post(
        f"/api/v1/approvals/requests/{req['id']}/approve",
        json={"notes": "Repeated approval attempt"},
        headers=admin_headers,
    )
    assert resp_reapp.status_code == 422
    assert "Cannot approve request in status 'APPROVED'" in resp_reapp.text

    # 4. Create another request and reject it
    resp2 = await client.post(
        "/api/v1/approvals/requests",
        json={"entity_type": "EXPENSE", "entity_id": str(uuid.uuid4()), "amount": "3000.00", "category": "EXPENSE"},
        headers=officer_headers,
    )
    assert resp2.status_code == 201
    req2 = resp2.json()

    resp_rej = await client.post(
        f"/api/v1/approvals/requests/{req2['id']}/reject",
        json={"rejection_reason": "Inadequate justification"},
        headers=treasurer_headers,
    )
    assert resp_rej.status_code == 200
    assert resp_rej.json()["current_status"] == "REJECTED"

    # Attempt to approve REJECTED request -> MUST FAIL (422)
    resp_app_rej = await client.post(
        f"/api/v1/approvals/requests/{req2['id']}/approve",
        json={"notes": "Revive rejected request attempt"},
        headers=admin_headers,
    )
    assert resp_app_rej.status_code == 422
    assert "Cannot approve request in status 'REJECTED'" in resp_app_rej.text

    # 5. Non-existent request approval -> 404
    resp_fake = await client.post(
        f"/api/v1/approvals/requests/{uuid.uuid4()}/approve",
        json={"notes": "Fake request"},
        headers=admin_headers,
    )
    assert resp_fake.status_code == 404


# ==============================================================================
# 3. Document Vault Authenticated Encryption Robustness Probes
# ==============================================================================

@pytest.mark.asyncio
async def test_adv_vault_aes256gcm_structure_verification(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
):
    """
    ADVERSARIAL PROBE: Verify physical ciphertext payload structure on disk.
    AES-256-GCM format MUST adhere strictly to:
      - 96-bit random IV (12 bytes)
      - Ciphertext of exact plaintext length
      - 128-bit authentication tag (16 bytes)
      - Total file size = 12 + len(plaintext) + 16
      - SHA-256 integrity checksum recorded in database matches plaintext digest.
    """
    plaintext = b"STRICT CONFIDENTIAL AUDIT POLICY REPORT 2026: COOPERATIVE CAPITAL INVARIANTS"
    file_bytes = len(plaintext)
    expected_sha256 = hashlib.sha256(plaintext).hexdigest()

    files = {"file": ("audit_policy_2026.txt", plaintext, "text/plain")}
    data = {
        "entity_type": "BOARD_RESOLUTION",
        "entity_id": str(uuid.uuid4()),
        "is_confidential": "true",
    }
    resp = await client.post("/api/v1/vault/upload", data=data, files=files, headers=admin_headers)
    assert resp.status_code == 201
    doc = resp.json()

    assert doc["encryption_algorithm"] == "AES-256-GCM"
    assert doc["file_size_bytes"] == file_bytes
    assert doc["sha256_checksum"] == expected_sha256

    # Verify physical file structure on disk
    stmt = select(DocumentVault).where(DocumentVault.id == uuid.UUID(doc["id"]))
    doc_record = (await db_session.execute(stmt)).scalar_one()

    disk_path = Path(doc_record.storage_path)
    assert disk_path.exists(), f"Physical vault file missing at {disk_path}"

    raw_blob = disk_path.read_bytes()
    expected_total_length = 12 + file_bytes + 16
    assert len(raw_blob) == expected_total_length, (
        f"Vault payload size mismatch: expected {expected_total_length} bytes "
        f"(12 byte IV + {file_bytes} byte ciphertext + 16 byte tag), got {len(raw_blob)}"
    )

    # 12-byte IV inspection
    iv = raw_blob[:12]
    assert len(iv) == 12
    # Verify ciphertext + tag is file_bytes + 16
    ciphertext_and_tag = raw_blob[12:]
    assert len(ciphertext_and_tag) == file_bytes + 16


@pytest.mark.asyncio
async def test_adv_vault_tamper_detection_ciphertext_and_tag(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
):
    """
    ADVERSARIAL PROBE: Mutate single bits in ciphertext and authentication tag on disk.
    Any bit-level corruption MUST be immediately trapped by GCM authentication tag verification,
    returning HTTP 422 (or failing securely) and NEVER returning corrupted plaintext.
    """
    plaintext = b"TOP SECRET FINANCIAL DIRECTIVE: MALL PROJECT EXPENSE ALLOCATION 2026"
    files = {"file": ("secret_directive.bin", plaintext, "application/octet-stream")}
    data = {
        "entity_type": "BOARD_RESOLUTION",
        "entity_id": str(uuid.uuid4()),
        "is_confidential": "true",
    }
    resp = await client.post("/api/v1/vault/upload", data=data, files=files, headers=admin_headers)
    assert resp.status_code == 201
    doc = resp.json()
    doc_id = doc["id"]

    # 1. Normal round-trip retrieval works cleanly
    resp_clean = await client.get(f"/api/v1/vault/{doc_id}/download", headers=admin_headers)
    assert resp_clean.status_code == 200
    assert resp_clean.content == plaintext

    # Obtain physical path
    stmt = select(DocumentVault).where(DocumentVault.id == uuid.UUID(doc_id))
    doc_record = (await db_session.execute(stmt)).scalar_one()
    disk_path = Path(doc_record.storage_path)
    original_blob = disk_path.read_bytes()

    # 2. Tamper Test A: Flip a bit inside the ciphertext body (byte index 18)
    tampered_ciphertext = bytearray(original_blob)
    tampered_ciphertext[18] ^= 0x01
    disk_path.write_bytes(tampered_ciphertext)

    resp_tampered_ct = await client.get(f"/api/v1/vault/{doc_id}/download", headers=admin_headers)
    assert resp_tampered_ct.status_code == 422, (
        f"Expected 422 for tampered ciphertext, got {resp_tampered_ct.status_code}: {resp_tampered_ct.text}"
    )
    assert "Cryptographic authentication failed" in resp_tampered_ct.text

    # 3. Tamper Test B: Flip a bit inside the 16-byte authentication tag (last byte)
    tampered_tag = bytearray(original_blob)
    tampered_tag[-1] ^= 0x01
    disk_path.write_bytes(tampered_tag)

    resp_tampered_tag = await client.get(f"/api/v1/vault/{doc_id}/download", headers=admin_headers)
    assert resp_tampered_tag.status_code == 422, (
        f"Expected 422 for tampered tag, got {resp_tampered_tag.status_code}: {resp_tampered_tag.text}"
    )
    assert "Cryptographic authentication failed" in resp_tampered_tag.text

    # 4. Tamper Test C: Truncate file payload below 28 bytes (< 12 bytes IV + 16 bytes tag)
    disk_path.write_bytes(original_blob[:15])

    resp_truncated = await client.get(f"/api/v1/vault/{doc_id}/download", headers=admin_headers)
    assert resp_truncated.status_code == 422, (
        f"Expected 422 for truncated payload, got {resp_truncated.status_code}: {resp_truncated.text}"
    )
    assert "Corrupted encrypted payload" in resp_truncated.text

    # Restore original file for test teardown
    disk_path.write_bytes(original_blob)


@pytest.mark.asyncio
async def test_adv_vault_wrong_key_decryption(
    db_session: AsyncSession,
    admin_user: User,
):
    """
    ADVERSARIAL PROBE: Attempt decryption of vault document using an unauthorized/incorrect AES-256 key.
    AES-256-GCM MUST reject with InvalidTag / ValidationError.
    """
    plaintext = b"BOARD MINUTES: EMERGENCY DIVIDEND QUARANTINE RESOLUTION"
    doc = await document_vault_service.store_document(
        db=db_session,
        entity_type="MEETING_MINUTES",
        entity_id=uuid.uuid4(),
        filename="minutes_confidential.pdf",
        content_type="application/pdf",
        data=plaintext,
        user=admin_user,
    )
    await db_session.commit()

    # 1. Read stored payload
    raw_payload = Path(doc.storage_path).read_bytes()
    iv = raw_payload[:12]
    ciphertext = raw_payload[12:]

    # 2. Direct cryptographic probe: Decrypt with forged/wrong 256-bit key
    wrong_key = hashlib.sha256(b"malicious_attacker_wrong_vault_key_12345678").digest()
    bad_aesgcm = AESGCM(wrong_key)

    with pytest.raises(InvalidTag):
        bad_aesgcm.decrypt(iv, ciphertext, doc.entity_type.encode("utf-8"))

    # 3. Service-layer probe: Temporarily alter master key derivation
    original_get_key = document_vault_service._get_encryption_key
    document_vault_service._get_encryption_key = lambda: wrong_key

    try:
        with pytest.raises(ValidationError, match="Cryptographic authentication failed"):
            await document_vault_service.retrieve_document(db_session, doc.id, admin_user)
    finally:
        # Strictly restore key derivation
        document_vault_service._get_encryption_key = original_get_key


@pytest.mark.asyncio
async def test_adv_vault_sha256_checksum_integrity_verification(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
):
    """
    ADVERSARIAL PROBE: Invariant verification of SHA-256 plaintext integrity checksum.
    If database checksum is tampered with, retrieval MUST fail with checksum mismatch.
    """
    plaintext = b"TENANCY LEASE AGREEMENT: COMMERCIAL SHOP #12"
    files = {"file": ("lease_shop12.pdf", plaintext, "application/pdf")}
    data = {
        "entity_type": "LEASE_AGREEMENT",
        "entity_id": str(uuid.uuid4()),
        "is_confidential": "true",
    }
    resp = await client.post("/api/v1/vault/upload", data=data, files=files, headers=admin_headers)
    assert resp.status_code == 201
    doc = resp.json()

    # Corrupt the sha256_checksum stored in the database record
    stmt = select(DocumentVault).where(DocumentVault.id == uuid.UUID(doc["id"]))
    doc_record = (await db_session.execute(stmt)).scalar_one()
    doc_record.sha256_checksum = "0000000000000000000000000000000000000000000000000000000000000000"
    await db_session.commit()

    # Attempt download -> MUST FAIL with SHA-256 integrity checksum mismatch (422)
    resp_dl = await client.get(f"/api/v1/vault/{doc['id']}/download", headers=admin_headers)
    assert resp_dl.status_code == 422
    assert "SHA-256 integrity checksum mismatch" in resp_dl.text


@pytest.mark.asyncio
async def test_adv_vault_rbac_confidentiality_boundaries(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    member_user: User,
    auditor_user: User,
    officer_user: User,
    admin_headers: dict[str, str],
    member_headers: dict[str, str],
    auditor_headers: dict[str, str],
    officer_headers: dict[str, str],
):
    """
    ADVERSARIAL PROBE: Strict Role-Based Access Control on document vault retrieval:
      - Member cannot download confidential BOARD_RESOLUTION (403).
      - Officer cannot download AUDIT_REPORT (requires AUDITOR) (403).
      - Member cannot download another member's MEMBER_KYC document (403).
      - Member CAN download their own bound MEMBER_KYC document (200).
    """
    # 1. BOARD_RESOLUTION: Admin/Auditor/Officer allowed; Member blocked
    files_res = {"file": ("board_resolution_2026.pdf", b"CONFIDENTIAL BOARD RESOLUTION", "application/pdf")}
    resp = await client.post(
        "/api/v1/vault/upload",
        data={"entity_type": "BOARD_RESOLUTION", "entity_id": str(uuid.uuid4()), "is_confidential": "true"},
        files=files_res,
        headers=admin_headers,
    )
    assert resp.status_code == 201
    doc_res = resp.json()

    resp_mem = await client.get(f"/api/v1/vault/{doc_res['id']}/download", headers=member_headers)
    assert resp_mem.status_code == 403, f"Member must be forbidden from BOARD_RESOLUTION, got {resp_mem.status_code}"

    resp_aud = await client.get(f"/api/v1/vault/{doc_res['id']}/download", headers=auditor_headers)
    assert resp_aud.status_code == 200

    # 2. AUDIT_REPORT: Auditor allowed; Officer blocked
    files_audit = {"file": ("annual_audit_2026.pdf", b"INTERNAL AUDIT REPORT", "application/pdf")}
    resp = await client.post(
        "/api/v1/vault/upload",
        data={"entity_type": "AUDIT_REPORT", "entity_id": str(uuid.uuid4()), "is_confidential": "true"},
        files=files_audit,
        headers=admin_headers,
    )
    assert resp.status_code == 201
    doc_audit = resp.json()

    resp_off = await client.get(f"/api/v1/vault/{doc_audit['id']}/download", headers=officer_headers)
    assert resp_off.status_code == 403, f"Officer must be forbidden from AUDIT_REPORT, got {resp_off.status_code}"

    resp_aud2 = await client.get(f"/api/v1/vault/{doc_audit['id']}/download", headers=auditor_headers)
    assert resp_aud2.status_code == 200

    # 3. MEMBER_KYC: Ownership check
    # Create Member A and link member_user to Member A
    member_a = Member(
        id=uuid.uuid4(),
        member_number="MEM-VAULT-A",
        full_name="Abebech Gobena",
        phone="+251911333444",
        date_joined=date(2025, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(member_a)
    member_user.member_id = member_a.id
    await db_session.commit()

    other_member_id = uuid.uuid4()

    # Upload KYC for Other Member
    files_kyc_other = {"file": ("passport_other.jpg", b"OTHER MEMBER PASSPORT IMAGE", "image/jpeg")}
    resp = await client.post(
        "/api/v1/vault/upload",
        data={"entity_type": "MEMBER_KYC", "entity_id": str(other_member_id), "is_confidential": "true"},
        files=files_kyc_other,
        headers=admin_headers,
    )
    assert resp.status_code == 201
    doc_kyc_other = resp.json()

    # Member A attempts to download Other Member's KYC -> MUST FAIL (403)
    resp_unauth_kyc = await client.get(f"/api/v1/vault/{doc_kyc_other['id']}/download", headers=member_headers)
    assert resp_unauth_kyc.status_code == 403, (
        f"Member A must not access Other Member KYC, got {resp_unauth_kyc.status_code}"
    )

    # Upload KYC for Member A
    files_kyc_a = {"file": ("national_id_a.jpg", b"MEMBER A NATIONAL ID CARD", "image/jpeg")}
    resp = await client.post(
        "/api/v1/vault/upload",
        data={"entity_type": "MEMBER_KYC", "entity_id": str(member_a.id), "is_confidential": "true"},
        files=files_kyc_a,
        headers=admin_headers,
    )
    assert resp.status_code == 201
    doc_kyc_a = resp.json()

    # Member A downloads OWN KYC -> 200 OK
    resp_own_kyc = await client.get(f"/api/v1/vault/{doc_kyc_a['id']}/download", headers=member_headers)
    assert resp_own_kyc.status_code == 200
    assert resp_own_kyc.content == b"MEMBER A NATIONAL ID CARD"
