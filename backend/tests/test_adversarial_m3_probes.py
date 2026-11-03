"""
Empirical Adversarial Verification Suite for Milestone 3 (Operational Workflows & Negative Invariants).
Author: challenger_m3_2 (Empirical Adversarial Challenger Agent).

Scope of Invariant Probes:
1. Maker-Checker Segregation of Duties Probe:
   - Creator self-approval via API (HTTP 403)
   - Creator self-approval via ExpenseService (AuthorizationError)
   - Raw SQL setting approved_by == created_by (IntegrityError / DB check constraint ck_expenses_no_self_approval)
   - Independent second-user approval succeeds
   - Re-approval of already approved expense rejected (InvalidStateTransitionError)

2. UBR-3 Policy Segregation Probe:
   - Journal entry for RENTAL crediting member_id rejected (BusinessValidationError citing UBR-3)
   - Journal entry crediting Account 4020 and 2010/3010 rejected (BusinessValidationError citing UBR-3)
   - Commercial rental income workflow posts zero member dividend and zero member credit

3. Precision & Decimal Scale-2 Probe:
   - Contributions API: member_amount and operating_amount reject float, 3+ decimals, negative, NaN, Infinity (HTTP 422)
   - Expenses API: amount rejects float, 3+ decimals, negative, NaN, Infinity (HTTP 422)
   - Property Rental API: amount rejects float, 3+ decimals, negative, NaN, Infinity (HTTP 422)
   - Bank Suspense API: amount rejects float, 3+ decimals, negative, NaN, Infinity (HTTP 422)

4. Inactive & Exited Member Probe:
   - Recording contribution for EXITED member rejected via API (HTTP 400/422)
   - Recording contribution for EXITED member rejected via ContributionService (BusinessValidationError)
   - Recording contribution for SUSPENDED member rejected via ContributionService (BusinessValidationError)
   - Recording contribution for nonexistent member rejected (NotFoundError)

5. Duplicate Bank Reference Probe:
   - Duplicate bank_reference in contributions rejected via API (HTTP 409 Conflict)
   - Duplicate bank_reference in contributions rejected via ContributionService (DuplicateError)
   - Duplicate bank_reference in commercial rental income rejected via API (HTTP 409 Conflict)
   - Duplicate bank_reference in commercial rental income rejected via PropertyService (DuplicateError)
   - Duplicate bank_reference in bank suspense deposits rejected via API (HTTP 409 Conflict)
   - Duplicate bank_reference in bank suspense deposits rejected via BankReconciliationService (DuplicateError)
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import (
    ConfigValueType,
    ExpenseCategory,
    MemberStatus,
)
from app.core.exceptions import (
    AuthorizationError,
    BusinessValidationError,
    DuplicateError,
    NotFoundError,
)
from app.models.ledger import JournalEntry, JournalLine
from app.models.member import Member
from app.models.property import Property
from app.models.rental import RentalUnit
from app.models.system_config import SystemConfig
from app.models.user import User
from app.schemas.bank import SuspenseDepositCreate
from app.schemas.contribution import ContributionCreate
from app.schemas.expense import ExpenseCreate
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.schemas.property import RentalIncomeCreate
from app.services.bank_service import bank_service
from app.services.contribution_service import contribution_service
from app.services.expense_service import expense_service
from app.services.ledger_service import ledger_service
from app.services.property_service import property_service

pytestmark = [pytest.mark.asyncio]


@pytest.fixture
async def bootstrap_config(db_session: AsyncSession, admin_user: User) -> dict[str, str]:
    """Seed canonical system configuration settings for testing."""
    configs = [
        ("MEMBERSHIP_OPEN", "true", ConfigValueType.BOOLEAN, "Allow new member registration"),
        ("SHARE_VALUE", "5000.00", ConfigValueType.DECIMAL, "Price per cooperative share"),
        ("SHARES_PER_MEMBER", "12", ConfigValueType.INTEGER, "Baseline shares per admitted member"),
        ("MEMBER_CONTRIBUTION_AMOUNT", "300.00", ConfigValueType.DECIMAL, "Monthly member equity/project contribution"),
        ("OPERATING_CONTRIBUTION_AMOUNT", "50.00", ConfigValueType.DECIMAL, "Monthly operating expense contribution"),
        ("COOPERATIVE_NAME", "Ethiopian Women's Cooperative Union", ConfigValueType.STRING, "Official cooperative legal entity name"),
        ("CURRENCY_CODE", "ETB", ConfigValueType.STRING, "Ethiopian Birr"),
    ]
    for key, val, vtype, desc in configs:
        cfg = SystemConfig(
            id=uuid.uuid4(),
            config_key=key,
            config_value=val,
            value_type=vtype.value if hasattr(vtype, "value") else str(vtype),
            description=desc,
            effective_from=date(2020, 1, 1),
            effective_to=None,
            created_by=admin_user.id,
        )
        db_session.add(cfg)
    await db_session.commit()
    return {k: v for k, v, _, _ in configs}


# =============================================================================
# PROBE 1: MAKER-CHECKER SEGREGATION OF DUTIES PROBE
# =============================================================================


async def test_probe_1a_expense_self_approval_service_rejected(
    db_session: AsyncSession, admin_user: User
):
    """Maker-Checker: Creator cannot approve own expense voucher via ExpenseService."""
    expense_data = ExpenseCreate(
        amount=Decimal("1500.00"),
        expense_date=date.today(),
        category=ExpenseCategory.ADMINISTRATIVE,
        vendor="Addis Office Supplies",
        description="Printer toner cartridges",
    )
    expense = await expense_service.create_expense(
        db_session, data=expense_data, user_id=admin_user.id
    )
    await db_session.flush()

    assert expense.created_by == admin_user.id
    assert expense.status == "SUBMITTED"

    # Maker attempting to approve own expense
    with pytest.raises(AuthorizationError, match="Maker-Checker violation"):
        await expense_service.approve_expense(
            db_session, expense_id=expense.id, user_id=admin_user.id
        )


async def test_probe_1b_expense_self_approval_api_rejected(
    client: AsyncClient, db_session: AsyncSession, admin_headers: dict[str, str], admin_user: User
):
    """Maker-Checker: Creator cannot approve own expense voucher via REST API (HTTP 403 Forbidden)."""
    # 1. Create expense as admin_user
    create_payload = {
        "amount": "2500.00",
        "expense_date": "2026-04-10",
        "category": "MAINTENANCE",
        "vendor": "Addis Electrical Works",
        "description": "Generator maintenance",
    }
    create_res = await client.post("/api/v1/expenses", json=create_payload, headers=admin_headers)
    assert create_res.status_code in (200, 201), create_res.text
    expense_id = create_res.json()["id"]

    # 2. Attempt self-approval using admin_headers (same creator)
    approve_res = await client.post(
        f"/api/v1/expenses/{expense_id}/approve",
        json={"notes": "Self approval attempt"},
        headers=admin_headers,
    )
    assert approve_res.status_code == 403, (
        f"Expected 403 Forbidden for maker self-approval, got {approve_res.status_code}: {approve_res.text}"
    )


async def test_probe_1c_expense_second_user_approval_succeeds(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_headers: dict[str, str],
    officer_headers: dict[str, str],
    admin_user: User,
    officer_user: User,
):
    """Maker-Checker: Independent second authorized user (Officer) CAN approve expense created by Admin."""
    # 1. Admin creates expense
    create_res = await client.post(
        "/api/v1/expenses",
        json={
            "amount": "4000.00",
            "expense_date": "2026-04-12",
            "category": "UTILITIES",
            "vendor": "Ethio Electric Power",
            "description": "Commercial building monthly power bill",
        },
        headers=admin_headers,
    )
    assert create_res.status_code in (200, 201), create_res.text
    expense_id = create_res.json()["id"]

    # 2. Officer approves (different user)
    approve_res = await client.post(
        f"/api/v1/expenses/{expense_id}/approve",
        json={"notes": "Verified against electric utility invoice"},
        headers=officer_headers,
    )
    assert approve_res.status_code == 200, approve_res.text
    data = approve_res.json()
    assert data["status"] == "APPROVED"
    assert data["approved_by"] == str(officer_user.id)

    # 3. Double-approval must be rejected
    reapprove_res = await client.post(
        f"/api/v1/expenses/{expense_id}/approve",
        json={"notes": "Duplicate approval attempt"},
        headers=officer_headers,
    )
    assert reapprove_res.status_code in (400, 422)


async def test_probe_1d_expense_raw_sql_self_approval_check_constraint(
    db_session: AsyncSession, admin_user: User
):
    """Maker-Checker: Database-level CheckConstraint ck_expenses_no_self_approval blocks self-approval in SQL."""
    # Create valid expense
    exp_id = uuid.uuid4()
    await db_session.execute(
        text("""
            INSERT INTO coop.expenses (
                id, voucher_number, category, amount, expense_date,
                vendor, description, status, created_by, submitted_by, submitted_at
            ) VALUES (
                :id, :voucher, 'ADMINISTRATIVE', 800.00, CURRENT_DATE,
                'Legal Consultant', 'Bylaws advisory', 'SUBMITTED', :uid, :uid, CURRENT_TIMESTAMP
            )
        """),
        {"id": str(exp_id), "voucher": f"EXP-{uuid.uuid4().hex[:6].upper()}", "uid": str(admin_user.id)},
    )
    await db_session.flush()

    # Attack: Direct SQL UPDATE attempting to set approved_by = created_by
    with pytest.raises((IntegrityError, DBAPIError)):
        async with db_session.begin_nested():
            await db_session.execute(
                text("""
                    UPDATE coop.expenses
                    SET approved_by = created_by, status = 'APPROVED'
                    WHERE id = :id
                """),
                {"id": str(exp_id)},
            )
            await db_session.flush()


# =============================================================================
# PROBE 2: UBR-3 POLICY SEGREGATION PROBE (COMMERCIAL RENTALS)
# =============================================================================


async def test_probe_2a_ubr3_rental_with_member_id_rejected_service(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """UBR-3: Direct journal posting with RENTAL reference crediting member_id is blocked."""
    # Create member
    mem = Member(
        id=uuid.uuid4(),
        member_number=f"M-UBR3-{uuid.uuid4().hex[:4].upper()}",
        full_name="UBR3 Member",
        phone="+251911223344",
        date_joined=date(2024, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(mem)
    await db_session.flush()

    # Attempt to post RENTAL journal entry with credit to member_id
    payload = JournalEntryCreate.model_construct(
        entry_date=date.today(),
        reference_type="RENTAL",
        description="Illegal dividend distribution from rental proceeds",
        idempotency_key=str(uuid.uuid4()),
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("1000.00"), credit=Decimal("0.00")),
            JournalLineInput(
                account_code="4020",
                debit=Decimal("0.00"),
                credit=Decimal("1000.00"),
                member_id=mem.id,  # Illegal member dimension on rental
            ),
        ],
    )

    with pytest.raises(BusinessValidationError, match="UBR-3"):
        await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)


async def test_probe_2b_ubr3_rental_crediting_member_savings_rejected(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """UBR-3: Journal entry referencing Account 4020 (Rental Income) crediting 2010 (Member Refundable) is blocked."""
    mem = Member(
        id=uuid.uuid4(),
        member_number=f"M-UBR3B-{uuid.uuid4().hex[:4].upper()}",
        full_name="UBR3B Member",
        phone="+251911223355",
        date_joined=date(2024, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(mem)
    await db_session.flush()

    # Attempt crediting 2010 (Member Refundable Control) in a RENTAL entry
    payload = JournalEntryCreate.model_construct(
        entry_date=date.today(),
        reference_type="RENTAL",
        description="Diverting rental proceeds to member savings",
        idempotency_key=str(uuid.uuid4()),
        lines=[
            JournalLineInput(account_code="1010", debit=Decimal("2000.00"), credit=Decimal("0.00")),
            JournalLineInput(account_code="2010", debit=Decimal("0.00"), credit=Decimal("2000.00")),
        ],
    )

    with pytest.raises(BusinessValidationError, match="UBR-3"):
        await ledger_service.post_journal_entry(db_session, payload, user_id=admin_user.id)


async def test_probe_2c_ubr3_property_service_record_rental_strictly_segregated(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """UBR-3: PropertyService.record_rental_income credits 4020 strictly with zero member_id dimension."""
    # Create Property and Unit
    prop = Property(
        id=uuid.uuid4(),
        name="Commercial Mall Complex",
        address="Bole Medhanialem",
        property_type="MALL",
        total_units=10,
        acquisition_cost=Decimal("5000000.00"),
        created_by=admin_user.id,
    )
    db_session.add(prop)
    await db_session.flush()

    unit = RentalUnit(
        id=uuid.uuid4(),
        property_id=prop.id,
        unit_number="Shop-101",
        monthly_rent=Decimal("45000.00"),
        is_occupied=True,
    )
    db_session.add(unit)
    await db_session.flush()

    rental_data = RentalIncomeCreate(
        property_id=prop.id,
        unit_id=unit.id,
        tenant_name="Addis Supermarket Ltd",
        amount=Decimal("45000.00"),
        payment_date=date.today(),
        payment_method="BANK_TRANSFER",
        bank_reference=f"CBE-RENT-{uuid.uuid4().hex[:6].upper()}",
    )

    income = await property_service.record_rental_income(
        db_session, data=rental_data, user_id=admin_user.id
    )
    await db_session.flush()

    assert income.journal_entry_id is not None
    # Verify posted journal entry lines
    stmt_entry = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines).selectinload(JournalLine.account))
        .where(JournalEntry.id == income.journal_entry_id)
    )
    entry = (await db_session.execute(stmt_entry)).scalar_one()
    assert len(entry.lines) == 2
    for line in entry.lines:
        assert line.member_id is None, f"UBR-3 violation: Journal line has member_id={line.member_id}"
        if line.credit_amount > Decimal("0.00"):
            assert line.account.code == "4020", "Credit must belong strictly to Union Rental Income (4020)"
            assert line.credit_amount == Decimal("45000.00")


# =============================================================================
# PROBE 3: MONETARY PRECISION & SCALE-2 PROBE
# =============================================================================


@pytest.mark.parametrize(
    "invalid_amount",
    [
        300.5,           # Float forbidden
        "300.123",       # 3 decimal places
        "300.9999",      # 4 decimal places
        "-300.00",       # Negative amount
        "NaN",           # Non-finite
        "Infinity",      # Positive infinity
        "-Infinity",     # Negative infinity
    ],
)
async def test_probe_3a_contribution_precision_rejected(
    client: AsyncClient, admin_headers: dict[str, str], invalid_amount
):
    """Precision: Contributions API strictly rejects floats, scale > 2, negative, and non-finite numbers."""
    payload = {
        "member_id": str(uuid.uuid4()),
        "contribution_date": "2026-04-10",
        "member_amount": invalid_amount,
        "operating_amount": "50.00",
        "bank_reference": f"REF-{uuid.uuid4().hex[:6]}",
    }
    response = await client.post("/api/v1/contributions", json=payload, headers=admin_headers)
    assert response.status_code == 422, (
        f"Expected 422 Unprocessable Entity for invalid member_amount={invalid_amount}, got {response.status_code}"
    )


@pytest.mark.parametrize(
    "invalid_operating",
    [
        50.5,            # Float
        "50.555",        # 3 decimals
        "-50.00",        # Negative
        "NaN",           # Non-finite
        "Infinity",      # Infinity
    ],
)
async def test_probe_3b_contribution_operating_precision_rejected(
    client: AsyncClient, admin_headers: dict[str, str], invalid_operating
):
    """Precision: Contributions API strictly rejects invalid operating_amount."""
    payload = {
        "member_id": str(uuid.uuid4()),
        "contribution_date": "2026-04-10",
        "member_amount": "300.00",
        "operating_amount": invalid_operating,
        "bank_reference": f"REF-{uuid.uuid4().hex[:6]}",
    }
    response = await client.post("/api/v1/contributions", json=payload, headers=admin_headers)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "invalid_amount",
    [
        120.75,          # Float
        "120.456",       # 3 decimals
        "-100.00",       # Negative
        "NaN",           # Non-finite
        "Infinity",      # Infinity
    ],
)
async def test_probe_3c_expense_precision_rejected(
    client: AsyncClient, admin_headers: dict[str, str], invalid_amount
):
    """Precision: Expenses API strictly rejects floats, scale > 2, negative, and non-finite amounts."""
    payload = {
        "amount": invalid_amount,
        "expense_date": "2026-04-10",
        "category": "ADMINISTRATIVE",
        "vendor": "Office Depot",
        "description": "Paper supplies",
    }
    response = await client.post("/api/v1/expenses", json=payload, headers=admin_headers)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "invalid_amount",
    [
        5000.5,          # Float
        "5000.123",      # 3 decimals
        "-5000.00",      # Negative
        "NaN",           # Non-finite
        "Infinity",      # Infinity
    ],
)
async def test_probe_3d_rental_income_precision_rejected(
    client: AsyncClient, admin_headers: dict[str, str], invalid_amount
):
    """Precision: Commercial rental income API rejects invalid decimal formats."""
    payload = {
        "property_id": str(uuid.uuid4()),
        "unit_id": str(uuid.uuid4()),
        "tenant_name": "Tenant Shop",
        "amount": invalid_amount,
        "payment_date": "2026-04-10",
        "payment_method": "BANK_DEPOSIT",
        "bank_reference": f"REF-RENT-{uuid.uuid4().hex[:6]}",
    }
    response = await client.post("/api/v1/properties/rental-income", json=payload, headers=admin_headers)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "invalid_amount",
    [
        2000.5,          # Float
        "2000.999",      # 3 decimals
        "-2000.00",      # Negative
        "NaN",           # Non-finite
    ],
)
async def test_probe_3e_bank_suspense_precision_rejected(
    client: AsyncClient, admin_headers: dict[str, str], invalid_amount
):
    """Precision: Bank suspense deposit API rejects invalid decimal formats."""
    payload = {
        "amount": invalid_amount,
        "bank_reference": f"SUSP-{uuid.uuid4().hex[:6]}",
        "statement_date": "2026-04-10",
        "narrative": "Unidentified direct deposit",
    }
    response = await client.post("/api/v1/bank/suspense", json=payload, headers=admin_headers)
    assert response.status_code == 422


# =============================================================================
# PROBE 4: INACTIVE & EXITED MEMBER PROBE
# =============================================================================


async def test_probe_4a_exited_member_contribution_rejected_api(
    client: AsyncClient, db_session: AsyncSession, admin_headers: dict[str, str], bootstrap_config
):
    """Lifecycle: Attempt to post contribution for an EXITED member via API is rejected with 400/422."""
    # 1. Create and exit member
    mem_num = f"MEM-EXIT-{uuid.uuid4().hex[:6].upper()}"
    mem_res = await client.post(
        "/api/v1/members",
        json={"member_number": mem_num, "full_name": "Departed Member", "phone": "+251911776655", "date_joined": "2023-01-01"},
        headers=admin_headers,
    )
    assert mem_res.status_code == 201, mem_res.text
    member_id = mem_res.json()["id"]

    # Exit member
    exit_res = await client.post(
        f"/api/v1/members/{member_id}/exit",
        json={"exit_date": "2026-03-31", "exit_reason": "Relocated outside Addis"},
        headers=admin_headers,
    )
    assert exit_res.status_code == 200

    # 2. Attempt contribution for exited member
    contrib_payload = {
        "member_id": member_id,
        "contribution_date": "2026-04-10",
        "member_amount": "300.00",
        "operating_amount": "50.00",
        "bank_reference": f"CBE-EXIT-{uuid.uuid4().hex[:6]}",
    }
    contrib_res = await client.post("/api/v1/contributions", json=contrib_payload, headers=admin_headers)
    assert contrib_res.status_code in (400, 422), (
        f"Expected 400 or 422 for contribution on EXITED member, got {contrib_res.status_code}: {contrib_res.text}"
    )


async def test_probe_4b_exited_member_contribution_rejected_service(
    db_session: AsyncSession, admin_user: User
):
    """Lifecycle: ContributionService.record_contribution raises BusinessValidationError for EXITED member."""
    mem = Member(
        id=uuid.uuid4(),
        member_number=f"M-EXT-{uuid.uuid4().hex[:6].upper()}",
        full_name="Exited Member Service Test",
        phone="+251911000111",
        date_joined=date(2023, 1, 1),
        status=MemberStatus.EXITED,
        created_by=admin_user.id,
    )
    db_session.add(mem)
    await db_session.flush()

    contrib_data = ContributionCreate(
        member_id=mem.id,
        contribution_date=date.today(),
        member_amount=Decimal("300.00"),
        operating_amount=Decimal("50.00"),
        bank_reference=f"CBE-EXT-{uuid.uuid4().hex[:6]}",
    )

    with pytest.raises(BusinessValidationError, match="EXITED"):
        await contribution_service.record_contribution(
            db_session, data=contrib_data, user_id=admin_user.id
        )


async def test_probe_4c_suspended_member_contribution_rejected_service(
    db_session: AsyncSession, admin_user: User
):
    """Lifecycle: ContributionService.record_contribution raises BusinessValidationError for SUSPENDED member."""
    mem = Member(
        id=uuid.uuid4(),
        member_number=f"M-SUSP-{uuid.uuid4().hex[:6].upper()}",
        full_name="Suspended Member Service Test",
        phone="+251911000222",
        date_joined=date(2023, 1, 1),
        status=MemberStatus.SUSPENDED,
        created_by=admin_user.id,
    )
    db_session.add(mem)
    await db_session.flush()

    contrib_data = ContributionCreate(
        member_id=mem.id,
        contribution_date=date.today(),
        member_amount=Decimal("300.00"),
        operating_amount=Decimal("50.00"),
        bank_reference=f"CBE-SUSP-{uuid.uuid4().hex[:6]}",
    )

    with pytest.raises(BusinessValidationError, match="SUSPENDED"):
        await contribution_service.record_contribution(
            db_session, data=contrib_data, user_id=admin_user.id
        )


async def test_probe_4d_nonexistent_member_contribution_rejected(
    db_session: AsyncSession, admin_user: User
):
    """Lifecycle: ContributionService.record_contribution raises NotFoundError for non-existent member."""
    contrib_data = ContributionCreate(
        member_id=uuid.uuid4(),
        contribution_date=date.today(),
        member_amount=Decimal("300.00"),
        operating_amount=Decimal("50.00"),
        bank_reference=f"CBE-NONE-{uuid.uuid4().hex[:6]}",
    )

    with pytest.raises(NotFoundError):
        await contribution_service.record_contribution(
            db_session, data=contrib_data, user_id=admin_user.id
        )


# =============================================================================
# PROBE 5: DUPLICATE BANK REFERENCE PROBE
# =============================================================================


async def test_probe_5a_duplicate_bank_reference_contribution_api(
    client: AsyncClient, db_session: AsyncSession, admin_headers: dict[str, str], bootstrap_config
):
    """Duplicate Prevention: Submitting two contributions with identical bank_reference returns HTTP 409 Conflict."""
    # Create member
    mem_num = f"MEM-DUPREF-{uuid.uuid4().hex[:6].upper()}"
    mem_res = await client.post(
        "/api/v1/members",
        json={"member_number": mem_num, "full_name": "Dup Ref Member", "phone": "+251911883322", "date_joined": "2024-01-01"},
        headers=admin_headers,
    )
    assert mem_res.status_code == 201
    member_id = mem_res.json()["id"]

    shared_ref = f"CBE-DUP-REF-{uuid.uuid4().hex[:8].upper()}"
    payload = {
        "member_id": member_id,
        "contribution_date": "2026-04-10",
        "member_amount": "300.00",
        "operating_amount": "50.00",
        "bank_reference": shared_ref,
    }

    # First submission -> 200 or 201
    res1 = await client.post("/api/v1/contributions", json=payload, headers=admin_headers)
    assert res1.status_code in (200, 201), res1.text

    # Second submission with identical bank_reference -> MUST return 409 Conflict
    res2 = await client.post("/api/v1/contributions", json=payload, headers=admin_headers)
    assert res2.status_code == 409, (
        f"Expected 409 Conflict on duplicate contribution bank reference, got {res2.status_code}: {res2.text}"
    )


async def test_probe_5b_duplicate_bank_reference_contribution_service(
    db_session: AsyncSession, admin_user: User
):
    """Duplicate Prevention: ContributionService raises DuplicateError on repeated bank_reference."""
    mem = Member(
        id=uuid.uuid4(),
        member_number=f"M-DUP-{uuid.uuid4().hex[:6].upper()}",
        full_name="Duplicate Service Contributor",
        phone="+251911334411",
        date_joined=date(2024, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(mem)
    await db_session.flush()

    shared_ref = f"AWASH-DUP-{uuid.uuid4().hex[:8].upper()}"
    contrib_data = ContributionCreate(
        member_id=mem.id,
        contribution_date=date.today(),
        member_amount=Decimal("300.00"),
        operating_amount=Decimal("50.00"),
        bank_reference=shared_ref,
    )

    # First succeeds
    await contribution_service.record_contribution(db_session, contrib_data, user_id=admin_user.id)
    await db_session.flush()

    # Second must raise DuplicateError
    with pytest.raises(DuplicateError, match="already exists"):
        await contribution_service.record_contribution(db_session, contrib_data, user_id=admin_user.id)


async def test_probe_5c_duplicate_bank_reference_rental_income_api(
    client: AsyncClient, db_session: AsyncSession, admin_headers: dict[str, str], admin_user: User, seeded_accounts
):
    """Duplicate Prevention: Submitting two rental income records with identical bank_reference returns HTTP 409 Conflict."""
    prop = Property(
        id=uuid.uuid4(),
        name="Plaza Commercial Tower",
        address="Kazanchis",
        property_type="MALL",
        total_units=20,
        acquisition_cost=Decimal("12000000.00"),
        created_by=admin_user.id,
    )
    db_session.add(prop)
    await db_session.flush()

    unit = RentalUnit(
        id=uuid.uuid4(),
        property_id=prop.id,
        unit_number="Unit-201",
        monthly_rent=Decimal("15000.00"),
        is_occupied=True,
    )
    db_session.add(unit)
    await db_session.flush()

    shared_ref = f"RENT-DUP-{uuid.uuid4().hex[:8].upper()}"
    payload = {
        "property_id": str(prop.id),
        "unit_id": str(unit.id),
        "tenant_name": "Alpha Trading PLC",
        "amount": "15000.00",
        "payment_date": "2026-04-10",
        "payment_method": "BANK_TRANSFER",
        "bank_reference": shared_ref,
    }

    res1 = await client.post("/api/v1/properties/rental-income", json=payload, headers=admin_headers)
    assert res1.status_code == 201, res1.text

    res2 = await client.post("/api/v1/properties/rental-income", json=payload, headers=admin_headers)
    assert res2.status_code == 409, (
        f"Expected 409 Conflict on duplicate rental bank reference, got {res2.status_code}: {res2.text}"
    )


async def test_probe_5d_duplicate_bank_reference_rental_income_service(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Duplicate Prevention: PropertyService raises DuplicateError on repeated rental bank_reference."""
    prop = Property(
        id=uuid.uuid4(),
        name="Bole Commercial Center",
        address="Bole Road",
        property_type="MALL",
        total_units=15,
        acquisition_cost=Decimal("8000000.00"),
        created_by=admin_user.id,
    )
    db_session.add(prop)
    await db_session.flush()

    unit = RentalUnit(
        id=uuid.uuid4(),
        property_id=prop.id,
        unit_number="Unit-B1",
        monthly_rent=Decimal("8000.00"),
        is_occupied=True,
    )
    db_session.add(unit)
    await db_session.flush()

    shared_ref = f"RENT-SVC-DUP-{uuid.uuid4().hex[:8].upper()}"
    rental_data = RentalIncomeCreate(
        property_id=prop.id,
        unit_id=unit.id,
        tenant_name="Beta Pharmacy PLC",
        amount=Decimal("8000.00"),
        payment_date=date.today(),
        payment_method="BANK_TRANSFER",
        bank_reference=shared_ref,
    )

    await property_service.record_rental_income(db_session, rental_data, user_id=admin_user.id)
    await db_session.flush()

    with pytest.raises(DuplicateError, match="already recorded"):
        await property_service.record_rental_income(db_session, rental_data, user_id=admin_user.id)


async def test_probe_5e_duplicate_bank_reference_suspense_deposit(
    client: AsyncClient, db_session: AsyncSession, admin_headers: dict[str, str], admin_user: User, seeded_accounts
):
    """Duplicate Prevention: Submitting duplicate bank_reference in suspense deposit returns HTTP 409 Conflict."""
    shared_ref = f"SUSP-DUP-{uuid.uuid4().hex[:8].upper()}"
    payload = {
        "amount": "3500.00",
        "bank_reference": shared_ref,
        "statement_date": "2026-04-10",
        "narrative": "Mystery deposit via mobile banking",
    }

    res1 = await client.post("/api/v1/bank/suspense", json=payload, headers=admin_headers)
    assert res1.status_code == 201, res1.text

    res2 = await client.post("/api/v1/bank/suspense", json=payload, headers=admin_headers)
    assert res2.status_code == 409, (
        f"Expected 409 Conflict on duplicate suspense bank reference, got {res2.status_code}: {res2.text}"
    )


async def test_probe_5f_duplicate_bank_reference_suspense_service(
    db_session: AsyncSession, admin_user: User, seeded_accounts
):
    """Duplicate Prevention: BankReconciliationService raises DuplicateError on repeated suspense bank_reference."""
    shared_ref = f"SUSP-SVC-DUP-{uuid.uuid4().hex[:8].upper()}"
    suspense_data = SuspenseDepositCreate(
        amount=Decimal("6000.00"),
        bank_reference=shared_ref,
        statement_date=date.today(),
        narrative="Unknown transfer from branch 004",
    )

    await bank_service.park_suspense_deposit(db_session, suspense_data, user_id=admin_user.id)
    await db_session.flush()

    with pytest.raises(DuplicateError, match="already recorded"):
        await bank_service.park_suspense_deposit(db_session, suspense_data, user_id=admin_user.id)
