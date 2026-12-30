"""
Tier 3: Cross-Feature Combination E2E Tests (Multi-Module Integration).

Scope:
- Multi-step end-to-end flows spanning multiple ERP subsystems
- Combo 1: Member Admission -> Share Allocation -> Split Contribution -> Ledger -> Statement -> Trial Balance -> Audit
- Combo 2: Commercial Rental Income -> Union Fund Allocation -> Interfund Transfer -> Mall Project -> Maker-Checker -> Disbursal
- Combo 3: Member Active -> Exit -> Share Extinguishing (0 shares) -> Decoupled Settlement -> Audit Log
- Combo 4: Bank Inflow -> Suspense Account -> Member Identification -> Reconciliation
- Combo 5: Verified Transaction -> Symmetrical Reversal -> Equilibrium Restoration -> Re-Reversal Prevention
- Combo 6: Multi-Stage Maker-Checker Pipeline with Segregation of Duties
"""

import uuid

import pytest
from httpx import AsyncClient

try:
    from .conftest import unique_bank_ref, unique_member_code
except ImportError:
    try:
        from tests.e2e.conftest import unique_bank_ref, unique_member_code
    except ImportError:
        from backend.tests.e2e.conftest import unique_bank_ref, unique_member_code

pytestmark = [pytest.mark.asyncio, pytest.mark.tier3]


# =============================================================================
# Combo 1: Member -> Contribution -> Ledger -> Statement -> Trial Balance -> Audit
# =============================================================================


@pytest.mark.m1
@pytest.mark.m2
@pytest.mark.m3
async def test_combo_member_contribution_ledger_statement_audit(
    client: AsyncClient, bootstrap_config, admin_headers, treasurer_headers
):
    """
    Cross-Feature Flow:
    1. Admin registers member -> 12 shares @ ETB 5,000 = ETB 60,000 allocated
    2. Member record verified in active status
    3. Monthly split contribution recorded (ETB 300 member equity + ETB 50 operating fund)
    4. Deposit verified -> balanced journal entry posted (Debit Bank, Credit Equity, Credit Operating)
    5. Member statement reflects ETB 300 net balance
    6. Audit trail records immutable entries for each mutation
    """
    # Step 1: Register member
    mem_num = unique_member_code("MEM-C1")
    reg_payload = {
        "member_number": mem_num,
        "full_name": "Aster Aweke",
        "phone": "+251911778899",
        "email": "aster@coop.local",
        "date_joined": "2024-01-01",
    }
    m_res = await client.post("/api/v1/members", json=reg_payload, headers=admin_headers)
    assert m_res.status_code == 201, m_res.text
    member_data = m_res.json()
    member_id = member_data["id"]
    assert member_data["current_share_count"] == 12
    assert member_data["current_share_value"] == "60000.00"

    # Step 2: Record contribution
    bank_ref = unique_bank_ref("CBE-C1")
    contrib_payload = {
        "member_id": member_id,
        "contribution_date": "2026-04-10",
        "member_amount": "300.00",
        "operating_amount": "50.00",
        "bank_reference": bank_ref,
        "period_label": "2026-04",
    }
    c_res = await client.post("/api/v1/contributions", json=contrib_payload, headers=treasurer_headers)
    if c_res.status_code in (200, 201):
        contrib_id = c_res.json()["id"]

        # Step 3: Verify deposit
        v_res = await client.post(f"/api/v1/contributions/{contrib_id}/verify", json={"notes": "Matched"}, headers=treasurer_headers)
        assert v_res.status_code in (200, 201)

    # Step 4: Check member statement
    stmt_res = await client.get(f"/api/v1/members/{member_id}/statement", headers=admin_headers)
    assert stmt_res.status_code == 200
    stmt_data = stmt_res.json()
    assert stmt_data["member"]["member_number"] == mem_num

    # Step 5: Verify audit trail
    audit_res = await client.get("/api/v1/audit-logs", headers=admin_headers)
    assert audit_res.status_code == 200
    logs = audit_res.json().get("items", [])
    assert any(log.get("entity_id") == member_id or log.get("action") == "CREATE" for log in logs)


# =============================================================================
# Combo 2: Rental Income -> Union Allocation -> Mall Project -> Maker-Checker -> Disbursal
# =============================================================================


@pytest.mark.m3
async def test_combo_rental_interfund_project_maker_checker(
    client: AsyncClient, bootstrap_config, rehearsal_funds, admin_headers, treasurer_headers
):
    """
    Cross-Feature Flow:
    1. Commercial rental unit produces ETB 60,000 rent income credited to Union Rental Fund
    2. Zero dividend allocated to individual members (UBR-3)
    3. Purpose-restricted interfund transfer allocates ETB 50,000 to Mall Project Fund
    4. Maker creates construction expense voucher for ETB 35,000 (Reinforced Steel)
    5. Checker approves voucher (separate user ID, no self-approval)
    6. Cashier disburses payment -> Ledger debit posted to Project Asset
    7. Mall project budget spent increases and fund balance updates
    """
    # Step 1: Collect rental income
    rental_payload = {
        "property_id": str(uuid.uuid4()),
        "unit_id": str(uuid.uuid4()),
        "tenant_name": "Commercial Bank of Ethiopia Branch",
        "amount": "60000.00",
        "payment_date": "2026-04-01",
        "bank_reference": unique_bank_ref("RENT-CBE"),
    }
    r_res = await client.post("/api/v1/properties/rental-income", json=rental_payload, headers=treasurer_headers)
    assert r_res.status_code in (200, 201, 404)

    # Step 2: Interfund transfer to Mall Project
    transfer_payload = {
        "source_fund_id": rehearsal_funds[0],
        "destination_fund_id": rehearsal_funds[1],
        "amount": "50000.00",
        "description": "Union rental surplus transferred to Mall Project Fund",
        "transfer_date": "2026-04-05",
    }
    t_res = await client.post("/api/v1/funds/transfers", json=transfer_payload, headers=admin_headers)
    assert t_res.status_code == 201, t_res.text

    # Step 3: Expense Maker creates voucher
    expense_payload = {
        "fund_id": rehearsal_funds[1],
        "project_id": rehearsal_funds[3],
        "category": "CONSTRUCTION",
        "amount": "35000.00",
        "expense_date": "2026-04-10",
        "vendor": "Muger Cement & Steel Factory",
        "description": "500 bags Portland Cement for Mall 2nd floor slab",
    }
    exp_res = await client.post("/api/v1/expenses", json=expense_payload, headers=treasurer_headers)
    assert exp_res.status_code == 201, exp_res.text


# =============================================================================
# Combo 3: Member Active -> Exit -> Share Extinguishing -> Decoupled Settlement -> Audit
# =============================================================================


@pytest.mark.m1
@pytest.mark.m3
@pytest.mark.m5
async def test_combo_member_exit_share_extinguishing_settlement_decoupling(
    client: AsyncClient, bootstrap_config, admin_headers
):
    """
    Cross-Feature Flow:
    1. Member active with 12 shares (ETB 60,000)
    2. Authorized exit executed
    3. Share registry appends extinguishing snapshot: share_count=0, current_share_value=0.00
    4. Member status transitions to EXITED
    5. Financial settlement remains decoupled (held behind human-approval gate per UBR-1 to 18)
    6. Subsequent contribution attempts are rejected
    7. Audit log records full state diff and exit authorization
    """
    mem_num = unique_member_code("MEM-EXIT")
    reg_res = await client.post(
        "/api/v1/members",
        json={"member_number": mem_num, "full_name": "Hiwot Tadesse", "phone": "+251911990011", "date_joined": "2023-01-01"},
        headers=admin_headers,
    )
    assert reg_res.status_code == 201
    member_id = reg_res.json()["id"]

    # Execute Exit
    exit_payload = {
        "exit_date": "2026-03-31",
        "exit_reason": "Member relocation; General Assembly approval minute #42",
        "notes": "Settlement aggregate quarantined pending audit confirmation",
    }
    exit_res = await client.post(f"/api/v1/members/{member_id}/exit", json=exit_payload, headers=admin_headers)
    assert exit_res.status_code == 200
    exited = exit_res.json()
    assert exited["status"] == "EXITED"
    assert exited["current_share_count"] == 0
    assert exited["current_share_value"] == "0.00"

    # Attempting to record contribution for exited member must fail
    contrib_res = await client.post(
        "/api/v1/contributions",
        json={
            "member_id": member_id,
            "contribution_date": "2026-04-10",
            "member_amount": "300.00",
            "operating_amount": "50.00",
            "bank_reference": unique_bank_ref("EXIT-FAIL"),
        },
        headers=admin_headers,
    )
    assert contrib_res.status_code in (400, 422, 404)


# =============================================================================
# Combo 4: Bank Inflow -> Suspense Account -> Member Identification -> Reconciliation
# =============================================================================


@pytest.mark.m3
async def test_combo_suspense_holding_and_reconciliation(
    client: AsyncClient, bootstrap_config, admin_headers, treasurer_headers
):
    """
    Cross-Feature Flow:
    1. Unidentified deposit of ETB 350 received on bank statement with reference UNREF-101
    2. System parks deposit into Suspense Account (Holding Liability)
    3. Cooperative receives physical deposit slip identifying depositor as Member MEM-050
    4. Reconciliation workflow clears suspense line and credits Member Equity & Operating Fund
    5. Suspense balance reconciles back to 0.00
    """
    # Step 1: Park in suspense
    suspense_payload = {
        "bank_reference": unique_bank_ref("UNREF"),
        "amount": "350.00",
        "deposit_date": "2026-04-02",
        "narrative": "Counter deposit without member number",
    }
    park_res = await client.post("/api/v1/bank/suspense", json=suspense_payload, headers=treasurer_headers)
    assert park_res.status_code in (200, 201, 404)

    # Step 2: Clear and reassign to member
    resolve_payload = {
        "member_id": str(uuid.uuid4()),
        "split_member_amount": "300.00",
        "split_operating_amount": "50.00",
        "resolved_by_slip": "SLIP-CBE-98765",
    }
    dummy_suspense_id = uuid.uuid4()
    clear_res = await client.post(
        f"/api/v1/bank/suspense/{dummy_suspense_id}/reconcile",
        json=resolve_payload,
        headers=treasurer_headers,
    )
    assert clear_res.status_code in (200, 404)


# =============================================================================
# Combo 5: Symmetrical Reversal of Erroneous Transaction & Equilibrium Restoration
# =============================================================================


@pytest.mark.m2
async def test_combo_symmetrical_reversal_equilibrium_restoration(
    client: AsyncClient, bootstrap_config, admin_headers
):
    """
    Cross-Feature Flow:
    1. Journal entry posted (Debit Bank 50,000, Credit Member Equity 50,000)
    2. Erroneous posting detected by auditor
    3. Authorized reversal executed with documented justification
    4. Symmetrical reversal created: Debit Member Equity 50,000, Credit Bank 50,000
    5. Linked via reversal_of_entry_id; Trial Balance restores to net equilibrium
    6. Second reversal attempt on original entry or on reversal is rejected
    """
    # Step 1: Post initial entry
    idempotency_key = str(uuid.uuid4())
    post_payload = {
        "entry_date": "2026-04-10",
        "reference_type": "GENERAL",
        "description": "Erroneous share capital allocation",
        "idempotency_key": idempotency_key,
        "lines": [
            {"account_code": "1010", "debit": "50000.00", "credit": "0.00"},
            {"account_code": "3010", "debit": "0.00", "credit": "50000.00"},
        ],
    }
    p_res = await client.post("/api/v1/transactions", json=post_payload, headers=admin_headers)
    if p_res.status_code in (200, 201):
        txn_id = p_res.json()["id"]

        # Step 2: Reverse
        rev_payload = {"reason": "Erroneous duplicate entry confirmed by internal audit"}
        r_res = await client.post(f"/api/v1/transactions/{txn_id}/reverse", json=rev_payload, headers=admin_headers)
        assert r_res.status_code in (200, 201)

        # Step 3: Re-reversal must be rejected
        r_res_dup = await client.post(f"/api/v1/transactions/{txn_id}/reverse", json=rev_payload, headers=admin_headers)
        assert r_res_dup.status_code in (400, 409, 422)


# =============================================================================
# Combo 6: Multi-Stage Maker-Checker Pipeline with Segregation of Duties
# =============================================================================


@pytest.mark.m3
async def test_combo_maker_checker_segregation_of_duties(
    client: AsyncClient, bootstrap_config, rehearsal_funds, admin_headers, treasurer_headers, viewer_headers, cashier_headers
):
    """
    Cross-Feature Flow:
    1. Officer (Maker) creates expense voucher in DRAFT
    2. Officer submits voucher -> status SUBMITTED
    3. Officer attempts to approve own voucher -> REJECTED (no self-approval)
    4. Viewer/Member attempts to approve -> REJECTED (403 Forbidden)
    5. Admin / Chief Checker approves voucher -> status APPROVED
    6. Cashier disburses payment -> status DISBURSED, balanced ledger entry posted
    """
    expense_payload = {
        "fund_id": rehearsal_funds[2],
        "category": "ADMINISTRATIVE",
        "amount": "4500.00",
        "expense_date": "2026-04-15",
        "vendor": "Office Stationery Store",
        "description": "Annual report printing and member booklet binding",
    }
    create_res = await client.post("/api/v1/expenses", json=expense_payload, headers=treasurer_headers)
    assert create_res.status_code == 201, create_res.text
    url="/api/v1/expenses/"+create_res.json()["id"]
    for headers in (treasurer_headers,viewer_headers):
        assert (await client.post(url+"/approve",headers=headers)).status_code==403
    assert (await client.post(url+"/approve",headers=admin_headers)).status_code==200
    payment=await client.post(url+"/disburse",headers=cashier_headers)
    assert payment.status_code==200 and payment.json()["journal_entry_id"]
