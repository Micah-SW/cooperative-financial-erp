"""
Adversarial Challenger Suite: Milestone 8 (Workstream C: UBR Policy Quarantine & Ledger Invariants).

Empirically tests:
1. UBR Policy Quarantine:
   - UBR-2: Arrears monitoring in arrears_service.py is strictly informational.
            Zero unapproved penalties, zero interest calculations, zero automatic journal entries.
   - UBR-3: Commercial property leases in lease_service.py belong 100% to union funds.
            Rent payments credit Account 4020 with member_id = NULL. Zero member dividends/allocations.
   - UBR-9/16: Bank statement ingestion in bank_matching_service.py produces suggestions only.
               Zero automated balances posted to Suspense or Bank accounts without explicit human authorization.
   - UBR-15: Direct manual journal entries to 3090 Opening Balance Equity must remain blocked.
2. Financial Ledger Invariants & Retention Accounting:
   - Contractor Retention Accounting: Gross milestone 100,000 ETB with 5% retention posts:
       Dr 1050 Mall Asset (100,000.00), Cr 2040 Contractor Retention Payable (5,000.00), Cr 1010 Bank Control (95,000.00).
       On retention release: Dr 2040 (5,000.00), Cr 1010 (5,000.00).
       Exact double-entry balance sum(Dr) == sum(Cr) > 0.
   - Tenant Security Deposits: Escrow posts Dr 1010, Cr 2030 (Tenant Security Deposit Liability),
       and refund posts Dr 2030, Cr 1010.
   - Fixed-Point Decimal Scale-2 Enforcement: Empirical probe of float rejection, non-finite (NaN, Inf) rejection,
       and scale > 2 rejection across monetary validators and capability schemas.
   - Real-time Trial Balance Equilibrium: Diagnostic in advanced_report_service.py accurately detects
       ledger balance and reports any artificially injected ledger imbalance.
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import JournalEntryType
from app.core.exceptions import (
    BusinessValidationError,
    ValidationError,
)
from app.models.bank_account import BankAccount
from app.models.fund import Fund
from app.models.ledger import Account, JournalEntry, JournalLine
from app.models.member import Member, MemberStatus
from app.models.project import ContractorContract, Project, ProjectMilestone
from app.models.property import Property
from app.models.rental import Lease, RentalUnit
from app.models.user import User
from app.schemas.capability_expansion import (
    BankStatementSplitCreate,
    LeaseCreate,
    RentInvoicePayRequest,
)
from app.schemas.ledger import JournalEntryCreate, JournalLineInput, validate_decimal_scale_2
from app.schemas.settlement import SettlementCreateRequest
from app.services.advanced_report_service import advanced_report_service
from app.services.arrears_service import arrears_service
from app.services.bank_matching_service import bank_matching_service
from app.services.lease_service import lease_service
from app.services.ledger_service import ledger_service
from app.services.project_milestone_service import project_milestone_service


@pytest.mark.asyncio
async def test_challenger_ubr2_arrears_monitoring_strictly_informational(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    UBR-2 ADVERSARIAL CHALLENGE:
    Verify that arrears monitoring in arrears_service.py is strictly informational:
      - Zero unapproved penalties
      - Zero interest calculations
      - Zero automatic journal entries or balance mutations
    """
    # 1. Setup active member with joined date in 2025
    member = Member(
        id=uuid.uuid4(),
        member_number="MEM-CHALLENGE-UBR2",
        full_name="Challenger Arrears Member",
        phone="+251911887766",
        date_joined=date(2025, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(member)
    await db_session.commit()

    # 2. Generate 12-month contribution schedules for 2026 (ETB 350.00/mo)
    await arrears_service.generate_fiscal_year_schedules(db_session, 2026, admin_user.id)
    await db_session.commit()

    # Record baseline ledger row counts
    count_je_before = (await db_session.execute(select(func.count(JournalEntry.id)))).scalar_one()
    count_jl_before = (await db_session.execute(select(func.count(JournalLine.id)))).scalar_one()

    # 3. Calculate member arrears as of November 2026 (11 months of arrears = 11 * 350 = 3850 ETB)
    ref_date = date(2026, 11, 30)
    report = await arrears_service.calculate_member_arrears(db_session, member.id, as_of_date=ref_date)

    # Invariant Checks:
    assert report.is_quarantined_informational is True
    assert report.total_arrears == Decimal("3850.00")
    assert report.overdue_cycles_count == 11
    # Aging buckets must sum exactly to total_arrears with ZERO penalty or interest additions
    bucket_sum = (
        report.aging_buckets.current_due
        + report.aging_buckets.days_31_60
        + report.aging_buckets.days_61_90
        + report.aging_buckets.days_90_plus
    )
    assert bucket_sum == report.total_arrears
    assert "UBR-2" in report.notes

    # 4. Calculate summary across all members
    summary = await arrears_service.calculate_all_members_arrears_summary(db_session, as_of_date=ref_date)
    assert summary.total_members_in_arrears >= 1
    assert summary.total_arrears_amount >= Decimal("3850.00")

    # 5. Rigorous Empirical Invariant: ZERO Journal Entries or Journal Lines Created!
    count_je_after = (await db_session.execute(select(func.count(JournalEntry.id)))).scalar_one()
    count_jl_after = (await db_session.execute(select(func.count(JournalLine.id)))).scalar_one()

    assert count_je_after == count_je_before, "FAIL: Arrears service created unapproved JournalEntry records!"
    assert count_jl_after == count_jl_before, "FAIL: Arrears service created unapproved JournalLine records!"

    # 6. Verify Member status has NOT been automatically mutated/suspended
    await db_session.refresh(member)
    assert member.status == MemberStatus.ACTIVE


@pytest.mark.asyncio
async def test_challenger_ubr3_commercial_leases_union_funds_and_zero_dividends(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    UBR-3 ADVERSARIAL CHALLENGE:
    Verify commercial property leases belong 100% to union funds:
      - Rent payments credit Account 4020 with member_id = NULL
      - Any attempt to allocate rental income to members (member_id or Accounts 2010/3010) is blocked
    """
    # 1. Setup property, rental unit, bank account, and lease
    prop = Property(
        id=uuid.uuid4(),
        name="Challenger Commercial Mall",
        address="Bole Road, Addis Ababa",
        total_units=1,
        is_active=True,
        created_by=admin_user.id,
    )
    db_session.add(prop)

    unit = RentalUnit(
        id=uuid.uuid4(),
        property_id=prop.id,
        unit_number="CHAL-4020",
        floor_area_sqm=Decimal("75.00"),
        monthly_rent=Decimal("30000.00"),
        is_occupied=True,
    )
    db_session.add(unit)

    bank_acc = BankAccount(
        id=uuid.uuid4(),
        bank_name="Commercial Bank of Ethiopia",
        account_number="100099887711",
        account_holder="Women Coop Union",
        branch="Bole",
        is_active=True,
    )
    db_session.add(bank_acc)

    lease = Lease(
        id=uuid.uuid4(),
        lease_number="LSE-CHAL-001",
        rental_unit_id=unit.id,
        tenant_name="Challenger Retail Plc",
        tenant_phone="+251911223344",
        monthly_rent=Decimal("30000.00"),
        deposit_amount=Decimal("60000.00"),
        security_deposit_status="NOT_PAID",
        lease_start=date(2026, 1, 1),
        status="ACTIVE",
        created_by=admin_user.id,
    )
    db_session.add(lease)
    await db_session.commit()

    # 2. Generate monthly invoice and pay rent
    inv = await lease_service.generate_monthly_rent_invoices(
        db_session,
        period_label="March 2026",
        due_date=date(2026, 3, 31),
        user_id=admin_user.id,
        lease_id=lease.id,
    )
    await db_session.commit()

    paid_inv = await lease_service.record_rent_payment(
        db_session,
        invoice_id=inv.id,
        amount=Decimal("30000.00"),
        payment_date=date(2026, 3, 10),
        bank_reference="CBE-RENT-CHAL-001",
        bank_account_id=bank_acc.id,
        user_id=admin_user.id,
    )
    await db_session.commit()
    assert paid_inv.status == "PAID"

    # 3. Verify Account 4020 line in database strictly has member_id = NULL
    acc_4020 = (await db_session.execute(select(Account).where(Account.code == "4020"))).scalar_one()
    line_stmt = select(JournalLine).where(
        JournalLine.account_id == acc_4020.id,
        JournalLine.credit_amount == Decimal("30000.00"),
    )
    line = (await db_session.execute(line_stmt)).scalar_one()
    assert line.member_id is None, "UBR-3 VIOLATION: Rental income journal line has non-null member_id!"

    # 4. ADVERSARIAL ATTACK 1: Attempt to post journal entry crediting 4020 with a member_id
    member = Member(
        id=uuid.uuid4(),
        member_number="MEM-UBR3-ATTACK",
        full_name="Attacking Member",
        phone="+251911000111",
        date_joined=date(2025, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(member)
    await db_session.commit()

    acc_1010 = (await db_session.execute(select(Account).where(Account.code == "1010"))).scalar_one()

    illegal_je = JournalEntryCreate(
        entry_date=date(2026, 3, 15),
        description="Illegal dividend distribution attempt from rental proceeds",
        reference_type="RENTAL",
        reference_id=uuid.uuid4(),
        idempotency_key=f"illegal-rental-{uuid.uuid4().hex}",
        lines=[
            JournalLineInput(
                account_id=acc_1010.id,
                debit=Decimal("5000.00"),
                credit=Decimal("0.00"),
                description="Inflow",
            ),
            JournalLineInput(
                account_id=acc_4020.id,
                debit=Decimal("0.00"),
                credit=Decimal("5000.00"),
                member_id=member.id,  # VIOLATION: attaching member to rental income!
                description="Allocated to member",
            ),
        ],
    )
    with pytest.raises(BusinessValidationError, match="UBR-3"):
        await ledger_service.post_journal_entry(db_session, illegal_je, user_id=admin_user.id)

    # 5. ADVERSARIAL ATTACK 2: Attempt to credit Account 2010 or 3010 on a RENTAL entry
    acc_2010 = (await db_session.execute(select(Account).where(Account.code == "2010"))).scalar_one()
    illegal_je_equity = JournalEntryCreate(
        entry_date=date(2026, 3, 15),
        description="Illegal credit to member refundable liability on rental",
        reference_type="RENTAL",
        reference_id=uuid.uuid4(),
        idempotency_key=f"illegal-rental-eq-{uuid.uuid4().hex}",
        lines=[
            JournalLineInput(
                account_id=acc_1010.id,
                debit=Decimal("5000.00"),
                credit=Decimal("0.00"),
                description="Inflow",
            ),
            JournalLineInput(
                account_id=acc_2010.id,
                debit=Decimal("0.00"),
                credit=Decimal("5000.00"),
                description="Crediting member liability from rent",
            ),
        ],
    )
    with pytest.raises(BusinessValidationError, match="UBR-3"):
        await ledger_service.post_journal_entry(db_session, illegal_je_equity, user_id=admin_user.id)


@pytest.mark.asyncio
async def test_challenger_ubr9_16_bank_matching_suggestions_only_no_automated_ledger_mutations(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    UBR-9 & UBR-16 ADVERSARIAL CHALLENGE:
    Verify bank statement ingestion and candidate matching produces SUGGESTIONS ONLY:
      - Zero automated balance postings to Suspense (Account 2090) or Bank (Account 1010)
      - Lines remain UNRECONCILED
      - Split reconciliation validates sum(splits) == line.amount
    """
    # 1. Setup bank account
    bank_acc = BankAccount(
        id=uuid.uuid4(),
        bank_name="Awash Bank",
        account_number="200011223344",
        account_holder="Women Coop",
        branch="Main",
        is_active=True,
    )
    db_session.add(bank_acc)
    await db_session.commit()

    # 2. Ingest CSV with 3 lines
    csv_content = (
        b"date,reference,narrative,amount,balance\n"
        b"2026-04-01,AW-REF-001,Monthly Member Contribution MEM-0001,350.00,10350.00\n"
        b"2026-04-02,AW-REF-002,Shop Rent Unit 101,25000.00,35350.00\n"
        b"2026-04-03,AW-REF-003,Unidentified Direct Deposit,15000.00,50350.00\n"
    )

    batch = await bank_matching_service.create_statement_batch(
        db_session,
        bank_account_id=bank_acc.id,
        filename="april_2026_statement.csv",
        content=csv_content,
        file_format="CSV",
        uploaded_by=admin_user.id,
    )
    await db_session.commit()
    assert batch.total_lines == 3

    # Record baseline ledger row counts
    count_je_before = (await db_session.execute(select(func.count(JournalEntry.id)))).scalar_one()
    count_jl_before = (await db_session.execute(select(func.count(JournalLine.id)))).scalar_one()

    # 3. Run heuristic matching engine
    suggestions = await bank_matching_service.run_matching_engine(db_session, batch.id)
    await db_session.commit()
    assert len(suggestions) == 3

    # 4. Strict UBR-9/16 Invariant: Matching engine must NOT post to ledger!
    count_je_after = (await db_session.execute(select(func.count(JournalEntry.id)))).scalar_one()
    count_jl_after = (await db_session.execute(select(func.count(JournalLine.id)))).scalar_one()

    assert count_je_after == count_je_before, "UBR-9/16 VIOLATION: Heuristic matching engine automatically posted JournalEntry!"
    assert count_jl_after == count_jl_before, "UBR-9/16 VIOLATION: Heuristic matching engine automatically posted JournalLine!"

    # 5. ADVERSARIAL PROBE ON SPLIT RECONCILIATION:
    # Attempt split reconciliation where sum(splits) != line.amount
    line_to_split = suggestions[2]  # ETB 15,000.00
    invalid_splits = [
        BankStatementSplitCreate(
            split_index=1,
            amount=Decimal("10000.00"),
            target_type="OPERATING_INCOME",
            notes="Split 1",
        ),
        BankStatementSplitCreate(
            split_index=2,
            amount=Decimal("4000.00"),  # Total = 14,000 != 15,000!
            target_type="SUSPENSE_REMAINDER",
            notes="Split 2",
        ),
    ]
    with pytest.raises(ValidationError, match="does not equal line amount"):
        await bank_matching_service.create_split_reconciliation(
            db_session,
            statement_line_id=line_to_split.line_id,
            splits=invalid_splits,
            user_id=admin_user.id,
        )


@pytest.mark.asyncio
async def test_challenger_ubr15_opening_balance_equity_quarantine_blocks_manual_entries(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    UBR-15 ADVERSARIAL CHALLENGE:
    Verify direct manual journal entries to Account 3090 (Opening Balance Equity)
    are unconditionally BLOCKED unless executed through an approved cut-off batch import.
    """
    acc_3090 = (await db_session.execute(select(Account).where(Account.code == "3090"))).scalar_one()
    acc_1010 = (await db_session.execute(select(Account).where(Account.code == "1010"))).scalar_one()

    # 1. ADVERSARIAL PROBE: Manual journal entry with entry_type = GENERAL
    manual_je_general = JournalEntryCreate(
        entry_date=date(2026, 1, 1),
        description="Manual opening balance injection attempt",
        reference_type="MANUAL",
        entry_type="GENERAL",
        idempotency_key=f"manual-3090-general-{uuid.uuid4().hex}",
        lines=[
            JournalLineInput(
                account_id=acc_1010.id,
                debit=Decimal("100000.00"),
                credit=Decimal("0.00"),
                description="Debit Bank",
            ),
            JournalLineInput(
                account_id=acc_3090.id,
                debit=Decimal("0.00"),
                credit=Decimal("100000.00"),
                description="Credit Opening Balance Equity",
            ),
        ],
    )
    with pytest.raises(BusinessValidationError, match="UBR-15"):
        await ledger_service.post_journal_entry(db_session, manual_je_general, user_id=admin_user.id)

    # 2. ADVERSARIAL PROBE: Manual journal entry with entry_type = ADJUSTMENT
    manual_je_adj = JournalEntryCreate(
        entry_date=date(2026, 1, 1),
        description="Adjustment opening balance injection attempt",
        reference_type="ADJUSTMENT",
        entry_type="ADJUSTMENT",
        idempotency_key=f"manual-3090-adj-{uuid.uuid4().hex}",
        lines=[
            JournalLineInput(
                account_id=acc_1010.id,
                debit=Decimal("50000.00"),
                credit=Decimal("0.00"),
                description="Debit Bank",
            ),
            JournalLineInput(
                account_id=acc_3090.id,
                debit=Decimal("0.00"),
                credit=Decimal("50000.00"),
                description="Credit Opening Balance Equity",
            ),
        ],
    )
    with pytest.raises(BusinessValidationError, match="UBR-15"):
        await ledger_service.post_journal_entry(db_session, manual_je_adj, user_id=admin_user.id)

    # 3. Legitimate cut-off import MUST succeed
    legit_cutoff_je = JournalEntryCreate(
        entry_date=date(2026, 1, 1),
        description="Approved cut-off opening balance import",
        reference_type="CUT_OFF_IMPORT",
        entry_type="OPENING_BALANCE",
        idempotency_key=f"legit-3090-cutoff-{uuid.uuid4().hex}",
        lines=[
            JournalLineInput(
                account_id=acc_1010.id,
                debit=Decimal("100000.00"),
                credit=Decimal("0.00"),
                description="Debit Bank",
            ),
            JournalLineInput(
                account_id=acc_3090.id,
                debit=Decimal("0.00"),
                credit=Decimal("100000.00"),
                description="Credit Opening Balance Equity",
            ),
        ],
    )
    posted = await ledger_service.post_journal_entry(db_session, legit_cutoff_je, user_id=admin_user.id)
    assert posted.id is not None


@pytest.mark.asyncio
async def test_challenger_contractor_retention_accounting_and_release_invariants(
    db_session: AsyncSession, admin_user: User, treasurer_user: User, seeded_accounts, monkeypatch
):
    """
    CONTRACTOR RETENTION ACCOUNTING CHALLENGE:
    Verify gross milestone 100,000 ETB with 5% retention:
      - Milestone Disbursement:
          Dr 1050 Mall Asset: 100,000.00
          Cr 2040 Contractor Retention Payable: 5,000.00
          Cr 1010 Bank Control: 95,000.00
          sum(Dr) == sum(Cr) == 100,000.00 > 0
      - Retention Release:
          Dr 2040 Contractor Retention Payable: 5,000.00
          Cr 1010 Bank Control: 5,000.00
          sum(Dr) == sum(Cr) == 5,000.00 > 0
      - Account 2040 net balance returns to 0.00
      - Account 1050 asset value remains 100,000.00
    """
    # 1. Setup Mall Project & Ring-Fenced Fund
    mall_fund_id = uuid.UUID("10000000-0000-0000-0000-000000000003")
    mall_fund = Fund(
        id=mall_fund_id,
        name="Building & Mall Construction Capital Fund",
        fund_type="PROJECT",
        description="Ring-fenced Mall Construction Fund",
        current_balance=Decimal("500000.00"),
        is_active=True,
    )
    db_session.add(mall_fund)

    project = Project(
        fund_id=mall_fund_id,
        id=uuid.uuid4(),
        name="Commercial Mall Construction Phase 1",
        budget=Decimal("1000000.00"),
        spent=Decimal("0.00"),
        status="UNDER_CONSTRUCTION",
        start_date=date(2026, 1, 1),
        created_by=admin_user.id,
    )
    db_session.add(project)

    bank_acc = BankAccount(
        id=uuid.uuid4(),
        bank_name="Dashen Bank",
        account_number="500011223344",
        account_holder="Mall Project Escrow",
        branch="Main",
        is_active=True,
    )
    db_session.add(bank_acc)

    contract = ContractorContract(
        id=uuid.uuid4(),
        project_id=project.id,
        contract_number="CONTR-CHALLENGER-01",
        contractor_name="Ethiopian General Contractors",
        contractor_tin="9988776655",
        contractor_phone="+251911223344",
        scope_of_work="Substructure & Foundation",
        total_contract_value=Decimal("500000.00"),
        retention_pct=Decimal("5.00"),  # 5% retention
        signed_date=date(2026, 1, 10),
        created_by=admin_user.id,
    )
    db_session.add(contract)

    # Milestone: Gross 100,000.00, Retention 5,000.00, Net 95,000.00
    milestone = ProjectMilestone(
        id=uuid.uuid4(),
        contract_id=contract.id,
        milestone_number=1,
        title="Foundation Milestone 1",
        deliverable_description="Completed foundation excavation and pouring",
        gross_amount=Decimal("100000.00"),
        retention_amount=Decimal("5000.00"),
        net_payable_amount=Decimal("95000.00"),
        status="CERTIFIED",
        engineer_certificate_ref="ENG-CERT-2026-001",
        certified_by="Chief Structural Engineer",
        certified_at=datetime.now(UTC),
    )
    db_session.add(milestone)
    await db_session.commit()

    # 2. Disburse Milestone (Maker-Checker: treasurer_user != contract creator admin_user)
    disbursed_m = await project_milestone_service.disburse_milestone(
        db_session,
        milestone_id=milestone.id,
        bank_account_id=bank_acc.id,
        approver_id=treasurer_user.id,
    )
    await db_session.commit()
    assert disbursed_m.status == "DISBURSED"

    # Verify Journal Entry for Milestone Disbursement
    acc_1050 = (await db_session.execute(select(Account).where(Account.code == "1050"))).scalar_one()
    acc_2040 = (await db_session.execute(select(Account).where(Account.code == "2040"))).scalar_one()
    acc_1010 = (await db_session.execute(select(Account).where(Account.code == "1010"))).scalar_one()

    # Find the journal entry
    je_stmt = (
        select(JournalEntry)
        .where(
            JournalEntry.source_type == "PROJECT_EXPENSE",
            JournalEntry.source_id == milestone.id,
        )
    )
    je_disb = (await db_session.execute(je_stmt)).scalar_one()

    lines_stmt = select(JournalLine).where(JournalLine.journal_entry_id == je_disb.id)
    lines_disb = (await db_session.execute(lines_stmt)).scalars().all()
    assert len(lines_disb) == 3

    dr_sum = sum(l.debit_amount for l in lines_disb)
    cr_sum = sum(l.credit_amount for l in lines_disb)
    assert dr_sum == Decimal("100000.00")
    assert cr_sum == Decimal("100000.00")
    assert dr_sum == cr_sum > Decimal("0.00")

    line_1050 = next(l for l in lines_disb if l.account_id == acc_1050.id)
    line_2040 = next(l for l in lines_disb if l.account_id == acc_2040.id)
    line_1010 = next(l for l in lines_disb if l.account_id == acc_1010.id)

    assert line_1050.debit_amount == Decimal("100000.00")
    assert line_1050.credit_amount == Decimal("0.00")
    assert line_2040.debit_amount == Decimal("0.00")
    assert line_2040.credit_amount == Decimal("5000.00")
    assert line_1010.debit_amount == Decimal("0.00")
    assert line_1010.credit_amount == Decimal("95000.00")

    # 3. Retrieve ContractorRetention record
    from app.models.project import ContractorRetention
    ret_stmt = select(ContractorRetention).where(ContractorRetention.milestone_id == milestone.id)
    retention = (await db_session.execute(ret_stmt)).scalar_one()
    assert retention.status == "HELD"
    assert retention.retention_amount == Decimal("5000.00")

    # Verify the lock before simulating the end of the defect period.
    from app.core.exceptions import BusinessValidationError
    with pytest.raises(BusinessValidationError,match="defect liability period"):
        await project_milestone_service.release_retention(db_session,retention.id,treasurer_user.id,bank_acc.id)
    # Advance the business clock to the actual due date without editing the retention.
    release_day = retention.release_due_date
    monkeypatch.setattr("app.services.controls.today", lambda: release_day)

    # 4. Release Retention
    released_ret = await project_milestone_service.release_retention(
        db_session,
        retention_id=retention.id,
        approver_id=treasurer_user.id,
        bank_account_id=bank_acc.id,
        notes="Defect liability period successfully concluded",
    )
    await db_session.commit()
    assert released_ret.status == "RELEASED"

    # Verify Journal Entry for Retention Release
    je_rel_stmt = (
        select(JournalEntry)
        .where(
            JournalEntry.source_type == "PROJECT_EXPENSE",
            JournalEntry.source_id == retention.id,
        )
    )
    je_rel = (await db_session.execute(je_rel_stmt)).scalar_one()
    assert je_rel.entry_date == release_day

    lines_rel_stmt = select(JournalLine).where(JournalLine.journal_entry_id == je_rel.id)
    lines_rel = (await db_session.execute(lines_rel_stmt)).scalars().all()
    assert len(lines_rel) == 2

    dr_rel_sum = sum(l.debit_amount for l in lines_rel)
    cr_rel_sum = sum(l.credit_amount for l in lines_rel)
    assert dr_rel_sum == Decimal("5000.00")
    assert cr_rel_sum == Decimal("5000.00")
    assert dr_rel_sum == cr_rel_sum > Decimal("0.00")

    rel_2040 = next(l for l in lines_rel if l.account_id == acc_2040.id)
    rel_1010 = next(l for l in lines_rel if l.account_id == acc_1010.id)
    assert rel_2040.debit_amount == Decimal("5000.00")
    assert rel_2040.credit_amount == Decimal("0.00")
    assert rel_1010.debit_amount == Decimal("0.00")
    assert rel_1010.credit_amount == Decimal("5000.00")

    # 5. Check Ledger Account Invariants:
    # Account 2040 total credits (5,000) minus total debits (5,000) == 0.00
    tot_2040_cr = (
        await db_session.execute(
            select(func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00"))).where(
                JournalLine.account_id == acc_2040.id
            )
        )
    ).scalar_one()
    tot_2040_dr = (
        await db_session.execute(
            select(func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00"))).where(
                JournalLine.account_id == acc_2040.id
            )
        )
    ).scalar_one()
    assert tot_2040_cr - tot_2040_dr == Decimal("0.00"), "FAIL: Account 2040 liability not fully settled!"

    # Account 1050 asset value remains exactly 100,000.00
    tot_1050_dr = (
        await db_session.execute(
            select(func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00"))).where(
                JournalLine.account_id == acc_1050.id
            )
        )
    ).scalar_one()
    assert tot_1050_dr == Decimal("100000.00")


@pytest.mark.asyncio
async def test_challenger_tenant_security_deposits_escrow_and_refund(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    TENANT SECURITY DEPOSITS CHALLENGE:
    Verify security deposit escrow and refund accounting:
      - Escrow Receipt:
          Dr 1010 Bank Control: 40,000.00
          Cr 2030 Tenant Security Deposit Liability: 40,000.00
          sum(Dr) == sum(Cr) == 40,000.00 > 0
      - Escrow Refund:
          Dr 2030 Tenant Security Deposit Liability: 40,000.00
          Cr 1010 Bank Control: 40,000.00
          sum(Dr) == sum(Cr) == 40,000.00 > 0
      - Net balance of Account 2030 returns to 0.00
    """
    # 1. Setup Property, Rental Unit, Bank Account, and Lease
    prop = Property(
        id=uuid.uuid4(),
        name="Escrow Deposit Complex",
        address="Kazanchis, Addis Ababa",
        total_units=1,
        is_active=True,
        created_by=admin_user.id,
    )
    db_session.add(prop)

    unit = RentalUnit(
        id=uuid.uuid4(),
        property_id=prop.id,
        unit_number="ESCROW-01",
        floor_area_sqm=Decimal("60.00"),
        monthly_rent=Decimal("20000.00"),
        is_occupied=True,
    )
    db_session.add(unit)

    bank_acc = BankAccount(
        id=uuid.uuid4(),
        bank_name="Awash Bank",
        account_number="700011223344",
        account_holder="Escrow Account",
        branch="Kazanchis",
        is_active=True,
    )
    db_session.add(bank_acc)

    lease = Lease(
        id=uuid.uuid4(),
        lease_number="LSE-ESCROW-001",
        rental_unit_id=unit.id,
        tenant_name="Escrow Tenant Corp",
        tenant_phone="+251911223344",
        monthly_rent=Decimal("20000.00"),
        deposit_amount=Decimal("40000.00"),  # 40,000 deposit
        security_deposit_status="NOT_PAID",
        lease_start=date(2026, 1, 1),
        status="ACTIVE",
        created_by=admin_user.id,
    )
    db_session.add(lease)
    await db_session.commit()

    # 2. Record Security Deposit Escrow Receipt
    rec_lease = await lease_service.record_security_deposit(
        db_session,
        lease_id=lease.id,
        bank_account_id=bank_acc.id,
        payment_date=date(2026, 1, 5),
        bank_reference="AWASH-DEP-ESCROW",
        user_id=admin_user.id,
    )
    await db_session.commit()
    assert rec_lease.security_deposit_status == "HELD"

    # Verify Escrow Journal Entry: Dr 1010 (40,000), Cr 2030 (40,000)
    acc_1010 = (await db_session.execute(select(Account).where(Account.code == "1010"))).scalar_one()
    acc_2030 = (await db_session.execute(select(Account).where(Account.code == "2030"))).scalar_one()

    je_escrow = (
        await db_session.execute(
            select(JournalEntry).where(JournalEntry.id == rec_lease.security_deposit_journal_id)
        )
    ).scalar_one()

    lines_escrow = (
        await db_session.execute(
            select(JournalLine).where(JournalLine.journal_entry_id == je_escrow.id)
        )
    ).scalars().all()
    assert len(lines_escrow) == 2

    assert sum(l.debit_amount for l in lines_escrow) == Decimal("40000.00")
    assert sum(l.credit_amount for l in lines_escrow) == Decimal("40000.00")

    line_1010 = next(l for l in lines_escrow if l.account_id == acc_1010.id)
    line_2030 = next(l for l in lines_escrow if l.account_id == acc_2030.id)
    assert line_1010.debit_amount == Decimal("40000.00")
    assert line_2030.credit_amount == Decimal("40000.00")

    # 3. Record Security Deposit Refund: Dr 2030 (40,000), Cr 1010 (40,000)
    refund_je = JournalEntryCreate(
        entry_date=date(2026, 12, 31),
        description=f"Security deposit refund for Lease {lease.lease_number} - Tenant: {lease.tenant_name}",
        reference_type="SECURITY_DEPOSIT_REFUND",
        reference_id=lease.id,
        idempotency_key=f"lease-sec-dep-refund-{lease.id}",
        lines=[
            JournalLineInput(
                account_id=acc_2030.id,
                debit=Decimal("40000.00"),
                credit=Decimal("0.00"),
                description=f"Release security deposit liability - {lease.tenant_name}",
            ),
            JournalLineInput(
                account_id=acc_1010.id,
                debit=Decimal("0.00"),
                credit=Decimal("40000.00"),
                bank_account_id=bank_acc.id,
                description=f"Security deposit refund disbursement - {lease.tenant_name}",
            ),
        ],
    )
    je_refund_posted = await ledger_service.post_journal_entry(db_session, refund_je, user_id=admin_user.id)
    await db_session.commit()
    assert je_refund_posted.id is not None

    # Verify Account 2030 is now exactly zero
    tot_2030_cr = (
        await db_session.execute(
            select(func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00"))).where(
                JournalLine.account_id == acc_2030.id
            )
        )
    ).scalar_one()
    tot_2030_dr = (
        await db_session.execute(
            select(func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00"))).where(
                JournalLine.account_id == acc_2030.id
            )
        )
    ).scalar_one()
    assert tot_2030_cr - tot_2030_dr == Decimal("0.00"), "FAIL: Account 2030 tenant deposit liability not fully cleared!"


@pytest.mark.asyncio
async def test_challenger_realtime_trial_balance_equilibrium_and_imbalance_detection(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """
    REAL-TIME TRIAL BALANCE EQUILIBRIUM & IMBALANCE DETECTION CHALLENGE:
    Verify advanced_report_service.py trial_balance_equilibrium:
      1. On balanced ledger: confirms sum(Dr) == sum(Cr), assets == liabilities + equity + (rev - exp),
         is_balanced == True, health_score == 100.00.
      2. On artificially injected ledger imbalance: detects imbalance, discrepancy > 0,
         is_balanced == False, health_score == 50.00.
    """
    # 1. Post a balanced journal entry
    acc_1010 = (await db_session.execute(select(Account).where(Account.code == "1010"))).scalar_one()
    acc_4010 = (await db_session.execute(select(Account).where(Account.code == "4010"))).scalar_one()

    je = JournalEntryCreate(
        entry_date=date(2026, 5, 1),
        description="Balanced contribution revenue posting",
        reference_type="CONTRIBUTION",
        reference_id=uuid.uuid4(),
        idempotency_key=f"tb-eq-balanced-{uuid.uuid4().hex}",
        lines=[
            JournalLineInput(
                account_id=acc_1010.id,
                debit=Decimal("15000.00"),
                credit=Decimal("0.00"),
                description="Cash inflow",
            ),
            JournalLineInput(
                account_id=acc_4010.id,
                debit=Decimal("0.00"),
                credit=Decimal("15000.00"),
                description="Operating contribution revenue",
            ),
        ],
    )
    await ledger_service.post_journal_entry(db_session, je, user_id=admin_user.id)
    await db_session.commit()

    # 2. Check Trial Balance Equilibrium: Balanced
    tb_res = await advanced_report_service.trial_balance_equilibrium(db_session)
    assert tb_res.is_balanced is True
    assert tb_res.discrepancy == Decimal("0.00")
    assert tb_res.balance_sheet_equation_holds is True
    assert tb_res.ledger_health_score == Decimal("100.00")
    assert tb_res.total_debits == tb_res.total_credits >= Decimal("15000.00")

    # 3. ADVERSARIAL ATTACK: Inject an artificial, raw imbalanced JournalLine directly to DB
    # Simulates catastrophic raw storage corruption or bypass
    corrupted_entry = JournalEntry(
        id=uuid.uuid4(),
        entry_date=date(2026, 5, 2),
        posted_at=datetime.now(UTC),
        source_type="MANUAL_CORRUPT",
        source_id=uuid.uuid4(),
        entry_type=JournalEntryType.GENERAL.value,
        description="Artificially injected imbalance for diagnostic stress test",
        idempotency_key=f"corrupt-{uuid.uuid4().hex}",
        payload_hash="corrupted_hash_payload",
        created_by=admin_user.id,
    )
    db_session.add(corrupted_entry)
    await db_session.flush()

    imbalanced_line = JournalLine(
        id=uuid.uuid4(),
        journal_entry_id=corrupted_entry.id,
        line_no=1,
        account_id=acc_1010.id,
        debit_amount=Decimal("9999.99"),  # Unpaired debit!
        credit_amount=Decimal("0.00"),
        description="Corrupted unpaired debit",
    )
    db_session.add(imbalanced_line)
    await db_session.commit()

    # 4. Check Trial Balance Equilibrium: MUST DETECT IMBALANCE!
    tb_corrupted = await advanced_report_service.trial_balance_equilibrium(db_session)
    assert tb_corrupted.is_balanced is False, "FAIL: Trial balance diagnostic failed to detect ledger imbalance!"
    assert tb_corrupted.discrepancy == Decimal("9999.99")
    assert tb_corrupted.balance_sheet_equation_holds is False
    assert tb_corrupted.ledger_health_score == Decimal("50.00")


def test_challenger_validate_decimal_scale_2_enforcement():
    """
    FIXED-POINT DECIMAL SCALE-2 ENFORCEMENT CHALLENGE:
    Rigorously verifies validate_decimal_scale_2:
      - Rejection of float types (no silent conversion of floats)
      - Rejection of non-finite values (NaN, Inf, -Inf)
      - Rejection of scale > 2 (e.g. 100.001)
      - Rejection of negative amounts
      - Rejection of values exceeding NUMERIC(15,2) limit (999,999,999,999.99)
      - Correct acceptance and quantization of valid scale <= 2 Decimals
    """
    # 1. Rejection of Floats
    with pytest.raises(ValueError, match="Float type forbidden"):
        validate_decimal_scale_2(100.5, "amount")

    with pytest.raises(ValueError, match="Float type forbidden"):
        validate_decimal_scale_2(0.0, "amount")

    # 2. Rejection of Non-Finite (NaN, Inf)
    with pytest.raises(ValueError, match="must be finite"):
        validate_decimal_scale_2(Decimal("NaN"), "amount")

    with pytest.raises(ValueError, match="must be finite"):
        validate_decimal_scale_2(Decimal("Infinity"), "amount")

    with pytest.raises(ValueError, match="must be finite"):
        validate_decimal_scale_2(Decimal("-Infinity"), "amount")

    # 3. Rejection of Scale > 2
    with pytest.raises(ValueError, match="exceeds 2 decimal places"):
        validate_decimal_scale_2(Decimal("100.123"), "amount")

    with pytest.raises(ValueError, match="exceeds 2 decimal places"):
        validate_decimal_scale_2(Decimal("0.001"), "amount")

    # 4. Rejection of Negative Values
    with pytest.raises(ValueError, match="cannot be negative"):
        validate_decimal_scale_2(Decimal("-0.01"), "amount")

    # 5. Rejection of Overflow (> 999,999,999,999.99)
    with pytest.raises(ValueError, match="exceeds NUMERIC"):
        validate_decimal_scale_2(Decimal("1000000000000.00"), "amount")

    # 6. Correct Acceptance of Scale <= 2
    assert validate_decimal_scale_2(Decimal("100.50"), "amount") == Decimal("100.50")
    assert validate_decimal_scale_2(Decimal("100.5"), "amount") == Decimal("100.50")
    assert validate_decimal_scale_2(Decimal(100), "amount") == Decimal("100.00")
    assert validate_decimal_scale_2("250.75", "amount") == Decimal("250.75")
    assert validate_decimal_scale_2(None, "amount") == Decimal("0.00")


def test_challenger_journal_line_and_settlement_scale_2_enforcement():
    """
    Verify core financial schemas strictly reject floats, non-finite values, and scale > 2.
    """
    # JournalLineInput
    with pytest.raises(ValueError, match="Float type forbidden"):
        JournalLineInput(debit=100.5, credit=Decimal("0.00"))

    with pytest.raises(ValueError, match="exceeds 2 decimal places"):
        JournalLineInput(debit=Decimal("100.123"), credit=Decimal("0.00"))

    with pytest.raises(ValueError, match="must be finite"):
        JournalLineInput(debit=Decimal("NaN"), credit=Decimal("0.00"))

    # SettlementCreateRequest
    with pytest.raises(ValueError):
        SettlementCreateRequest(
            member_id=uuid.uuid4(),
            total_approved_amount=100.5,  # float!
            notes="Exit settlement",
        )

    with pytest.raises(ValueError):
        SettlementCreateRequest(
            member_id=uuid.uuid4(),
            total_approved_amount=Decimal("100.555"),  # scale 3!
            notes="Exit settlement",
        )


def test_challenger_capability_expansion_schemas_scale_2_empirical_probe():
    """
    EMPIRICAL PROBE OF MILESTONE 8 CAPABILITY EXPANSION SCHEMAS:
    Documents the exact behavior of capability expansion request schemas
    (RentInvoicePayRequest, LeaseCreate, ProjectMilestoneCreate, BankStatementSplitCreate)
    when passed non-finite, float, and scale > 2 inputs.
    """
    # 1. Non-finite values (NaN / Inf) are rejected by Pydantic's finite_number check
    with pytest.raises(PydanticValidationError) as exc_info:
        RentInvoicePayRequest(amount=Decimal("nan"), payment_date=date.today(), bank_reference="REF1")
    assert "finite_number" in str(exc_info.value)

    with pytest.raises(PydanticValidationError) as exc_info:
        LeaseCreate(
            rental_unit_id=uuid.uuid4(),
            tenant_name="Tenant",
            tenant_phone="123456",
            monthly_rent=Decimal("inf"),
            lease_start=date.today(),
        )
    assert "finite_number" in str(exc_info.value)

    # 2. Scale > 2 and float inputs at the boundary:
    # When passing float or scale 3 to capability schemas, notice Pydantic converts float to Decimal
    r_float = RentInvoicePayRequest(amount=100.5, payment_date=date.today(), bank_reference="REF1")
    assert isinstance(r_float.amount, Decimal)

    with pytest.raises(ValueError,match="decimal places"):
        RentInvoicePayRequest(amount=Decimal("100.123"),payment_date=date.today(),bank_reference="REF1")
    with pytest.raises(ValueError,match="exceeds 2 decimal places"):
        JournalLineInput(debit=Decimal("100.123"),credit=Decimal("0.00"))
