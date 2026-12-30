"""
Adversarial Stress Test Suite for Milestone 1.

Author: challenger_m1_1
Target: Edge cases, precision, fail-closed configuration, future-dating, and idempotency.

Test Areas:
1. Malicious / Non-finite Decimals & Fractional Cents (NaN, Infinity, 1e999, 5000.001, etc.)
2. Missing Config Fail-Closed Behavior (Zero Fallback on registration & exit)
3. Future-Dated Config Isolation & Historical Querying
4. UserRole Validation (Accepting expanded roles, rejecting arbitrary roles at API & DB level)
5. Bootstrap Re-execution Idempotency (Testing single-row vs multiple historical rows)
"""

import uuid
from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError, MultipleResultsFound
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli import bootstrap_admin, bootstrap_config
from app.core.enums import ConfigValueType, MemberStatus, UserRole
from app.core.exceptions import BusinessValidationError, NotFoundError
from app.core.security import hash_password
from app.models.member import Member
from app.models.system_config import SystemConfig
from app.models.user import User
from app.schemas.member import MemberCreate, MemberExitRequest
from app.schemas.user import UserCreate
from app.services.config_service import config_service, validate_config_value
from app.services.member_service import member_service

# =============================================================================
# 1. Decimal & Precision Stress Tests
# =============================================================================


@pytest.mark.asyncio
async def test_adversarial_config_rejects_non_finite_and_malicious_decimals(
    client: AsyncClient,
    admin_headers: dict[str, str],
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Challenge: Config update must strictly reject non-finite decimals (NaN, Infinity),
    overflow values (> NUMERIC(15,2)), and fractional cents.
    """
    # Seed SHARE_VALUE first
    cfg = SystemConfig(
        id=uuid.uuid4(),
        config_key="SHARE_VALUE",
        config_value="5000.00",
        value_type=ConfigValueType.DECIMAL.value,
        description="Share value",
        effective_from=date(2026, 1, 1),
        effective_to=None,
        created_by=admin_user.id,
    )
    db_session.add(cfg)
    await db_session.commit()

    malicious_decimals = [
        "NaN",
        "-NaN",
        "+NaN",
        "sNaN",
        "Infinity",
        "-Infinity",
        "+Infinity",
        "inf",
        "-inf",
        "1e999",
        "-1e999",
        "999999999999999.99",  # exceeds NUMERIC(15,2) max 999,999,999,999.99
        "5000.001",           # 3 decimal places (fractional cent)
        "5000.00001",         # 5 decimal places
        "0.001",              # fractional cent
        "-5000.00",           # negative monetary amount
        "0.00",               # zero share value
        "abc",                # non-numeric string
        "5000,00",            # comma decimal separator
        " 5000.00.00 ",       # double decimal
    ]

    eff_day = 2
    for bad_input in malicious_decimals:
        eff_date = date(2026, 2, eff_day)
        payload = {
            "config_value": bad_input,
            "effective_from": eff_date.isoformat(),
        }
        res = await client.put("/api/v1/config/SHARE_VALUE", json=payload, headers=admin_headers)
        assert res.status_code == 422, (
            f"Adversarial input '{bad_input}' was unexpectedly accepted or did not return 422: "
            f"Status={res.status_code}, Body={res.text}"
        )


@pytest.mark.asyncio
async def test_adversarial_validate_config_value_direct():
    """Direct unit testing of validate_config_value across diverse edge inputs."""
    # Test DECIMAL
    for bad_val in ["NaN", "-Infinity", "1e999", "100.555", "-1.00", "0.00"]:
        with pytest.raises(BusinessValidationError):
            validate_config_value(bad_val, ConfigValueType.DECIMAL, key="SHARE_VALUE")

    # Valid DECIMAL with 0, 1, or 2 decimal places
    assert validate_config_value("5000", ConfigValueType.DECIMAL) == "5000"
    assert validate_config_value("5000.5", ConfigValueType.DECIMAL) == "5000.5"
    assert validate_config_value("5000.50", ConfigValueType.DECIMAL) == "5000.50"

    # Test INTEGER
    for bad_int in ["0", "-1", "12.5", "abc", "NaN"]:
        with pytest.raises(BusinessValidationError):
            validate_config_value(bad_int, ConfigValueType.INTEGER, key="SHARES_PER_MEMBER")

    # Test BOOLEAN
    for bad_bool in ["maybe", "2", "yes", "no", "trueish", ""]:
        with pytest.raises(BusinessValidationError):
            validate_config_value(bad_bool, ConfigValueType.BOOLEAN)

    # Test STRING
    for bad_str in ["", "   ", "\t\n"]:
        with pytest.raises(BusinessValidationError):
            validate_config_value(bad_str, ConfigValueType.STRING)


# =============================================================================
# 2. Missing Config Fail-Closed Behavior
# =============================================================================


@pytest.mark.asyncio
async def test_adversarial_create_member_fails_closed_when_membership_open_missing(
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Challenge: If MEMBERSHIP_OPEN is missing from the database,
    create_member must fail closed with BusinessValidationError ('Membership is currently closed').
    It must NEVER allow registration.
    """
    await db_session.execute(delete(SystemConfig))
    await db_session.commit()

    member_data = MemberCreate(
        member_number="ADV-001",
        full_name="Adversarial Candidate 1",
        phone="+251911000001",
        date_joined=date(2026, 10, 25),
    )

    with pytest.raises(BusinessValidationError) as exc_info:
        await member_service.create_member(
            db_session,
            data=member_data,
            user_id=admin_user.id,
        )
    assert "Membership is currently closed" in str(exc_info.value)


@pytest.mark.asyncio
async def test_adversarial_create_member_fails_closed_when_share_value_missing(
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Challenge: If MEMBERSHIP_OPEN=true but SHARE_VALUE is missing,
    create_member must strictly raise NotFoundError.
    It must NEVER silently fall back to Decimal('5000.00').
    """
    await db_session.execute(delete(SystemConfig))
    # Seed MEMBERSHIP_OPEN and SHARES_PER_MEMBER, but OMIT SHARE_VALUE
    db_session.add(
        SystemConfig(
            id=uuid.uuid4(),
            config_key="MEMBERSHIP_OPEN",
            config_value="true",
            value_type=ConfigValueType.BOOLEAN.value,
            description="Open",
            effective_from=date(2026, 1, 1),
            created_by=admin_user.id,
        )
    )
    db_session.add(
        SystemConfig(
            id=uuid.uuid4(),
            config_key="SHARES_PER_MEMBER",
            config_value="12",
            value_type=ConfigValueType.INTEGER.value,
            description="Shares",
            effective_from=date(2026, 1, 1),
            created_by=admin_user.id,
        )
    )
    await db_session.commit()

    member_data = MemberCreate(
        member_number="ADV-002",
        full_name="Adversarial Candidate 2",
        phone="+251911000002",
        date_joined=date(2026, 10, 25),
    )

    with pytest.raises(NotFoundError) as exc_info:
        await member_service.create_member(
            db_session,
            data=member_data,
            user_id=admin_user.id,
        )
    assert "SHARE_VALUE" in str(exc_info.value)


@pytest.mark.asyncio
async def test_adversarial_create_member_fails_closed_when_shares_per_member_missing(
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Challenge: If MEMBERSHIP_OPEN=true and SHARE_VALUE=5000.00, but SHARES_PER_MEMBER is missing,
    create_member must strictly raise NotFoundError.
    It must NEVER silently fall back to 12.
    """
    await db_session.execute(delete(SystemConfig))
    # Seed MEMBERSHIP_OPEN and SHARE_VALUE, but OMIT SHARES_PER_MEMBER
    db_session.add(
        SystemConfig(
            id=uuid.uuid4(),
            config_key="MEMBERSHIP_OPEN",
            config_value="true",
            value_type=ConfigValueType.BOOLEAN.value,
            description="Open",
            effective_from=date(2026, 1, 1),
            created_by=admin_user.id,
        )
    )
    db_session.add(
        SystemConfig(
            id=uuid.uuid4(),
            config_key="SHARE_VALUE",
            config_value="5000.00",
            value_type=ConfigValueType.DECIMAL.value,
            description="Share Value",
            effective_from=date(2026, 1, 1),
            created_by=admin_user.id,
        )
    )
    await db_session.commit()

    member_data = MemberCreate(
        member_number="ADV-003",
        full_name="Adversarial Candidate 3",
        phone="+251911000003",
        date_joined=date(2026, 10, 25),
    )

    with pytest.raises(NotFoundError) as exc_info:
        await member_service.create_member(
            db_session,
            data=member_data,
            user_id=admin_user.id,
        )
    assert "SHARES_PER_MEMBER" in str(exc_info.value)


@pytest.mark.asyncio
async def test_adversarial_member_exit_fails_closed_without_shares_and_missing_share_value(
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Challenge: If a member exists without recorded share snapshot and attempts to exit,
    and SHARE_VALUE is missing from config, exit_member must strictly raise NotFoundError.
    """
    await db_session.execute(delete(SystemConfig))
    await db_session.commit()

    # Create a member directly without shares
    member = Member(
        id=uuid.uuid4(),
        member_number="ADV-NO-SHARE",
        full_name="No Share Member",
        phone="+251911000099",
        date_joined=date(2026, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_user.id,
    )
    db_session.add(member)
    await db_session.commit()

    exit_data = MemberExitRequest(
        exit_date=date(2026, 10, 25),
        exit_reason="Adversarial exit test",
    )

    with pytest.raises(NotFoundError) as exc_info:
        await member_service.exit_member(
            db_session,
            member_id=member.id,
            data=exit_data,
            user_id=admin_user.id,
        )
    assert "SHARE_VALUE" in str(exc_info.value)


# =============================================================================
# 3. Future-Dated Config Isolation & Historical Retrieval
# =============================================================================


@pytest.mark.asyncio
async def test_adversarial_future_dated_config_isolation(
    client: AsyncClient,
    admin_headers: dict[str, str],
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Challenge: Future-dated config entries MUST NOT be returned as active for current queries.
    Current queries must see the prior active value.
    Queries as of the future date must see the future value.
    """
    await db_session.execute(delete(SystemConfig))
    # 1. Active record: 2026-01-01 -> 2026-11-30 @ 5000.00
    cfg_active = SystemConfig(
        id=uuid.uuid4(),
        config_key="SHARE_VALUE",
        config_value="5000.00",
        value_type=ConfigValueType.DECIMAL.value,
        description="Current share value",
        effective_from=date.today()-timedelta(days=30),
        effective_to=date.today()+timedelta(days=29),
        created_by=admin_user.id,
    )
    # 2. Future record: 2026-12-01 -> NULL @ 7500.00
    cfg_future = SystemConfig(
        id=uuid.uuid4(),
        config_key="SHARE_VALUE",
        config_value="7500.00",
        value_type=ConfigValueType.DECIMAL.value,
        description="Future share value",
        effective_from=date.today()+timedelta(days=30),
        effective_to=None,
        created_by=admin_user.id,
    )
    db_session.add(cfg_active)
    db_session.add(cfg_future)
    await db_session.commit()

    # Query without as_of (defaults to today, e.g. 2026-10-25)
    res_current = await client.get("/api/v1/config/SHARE_VALUE", headers=admin_headers)
    assert res_current.status_code == 200
    current_data = res_current.json()
    assert current_data["config_value"] == "5000.00", (
        f"Future value 7500.00 leaked into current config query! Got: {current_data}"
    )

    # Query as_of = 2026-11-15 (still in active window)
    res_mid = await client.get("/api/v1/config/SHARE_VALUE?as_of="+str(date.today()+timedelta(days=15)), headers=admin_headers)
    assert res_mid.status_code == 200
    assert res_mid.json()["config_value"] == "5000.00"

    # Query as_of = 2026-12-01 (effective date of new value)
    res_future = await client.get("/api/v1/config/SHARE_VALUE?as_of="+str(date.today()+timedelta(days=30)), headers=admin_headers)
    assert res_future.status_code == 200
    assert res_future.json()["config_value"] == "7500.00"

    # Query as_of = 2025-12-31 (before any record was effective)
    res_pre = await client.get("/api/v1/config/SHARE_VALUE?as_of=2025-12-31", headers=admin_headers)
    assert res_pre.status_code == 404


@pytest.mark.asyncio
async def test_adversarial_strictly_future_record_without_historical_record(
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Challenge: If a config key exists ONLY in the future (effective_from > today, no older version),
    current queries must raise NotFoundError, not return the pending future value.
    """
    await db_session.execute(delete(SystemConfig))
    future_cfg = SystemConfig(
        id=uuid.uuid4(),
        config_key="FUTURE_KEY",
        config_value="100.00",
        value_type=ConfigValueType.DECIMAL.value,
        description="Pending key",
        effective_from=date.today()+timedelta(days=30),
        effective_to=None,
        created_by=admin_user.id,
    )
    db_session.add(future_cfg)
    await db_session.commit()

    with pytest.raises(NotFoundError):
        await config_service.get(db_session, "FUTURE_KEY")


# =============================================================================
# 4. UserRole Validation Tests
# =============================================================================


def test_adversarial_user_role_pydantic_validation():
    """
    Challenge: UserCreate schema must accept all 7 canonical roles,
    and reject arbitrary, unauthorized role strings.
    """
    valid_roles = ["ADMIN", "OFFICER", "CASHIER", "AUDITOR", "MEMBER", "TREASURER", "VIEWER"]
    for role_str in valid_roles:
        uc = UserCreate(
            username=f"user_{role_str.lower()}",
            email=f"{role_str.lower()}@coop.local",
            full_name=f"User {role_str}",
            role=role_str,
            password="secure_password_123",
        )
        assert uc.role == UserRole(role_str)

    invalid_roles = ["SUPERUSER", "ROOT", "OPERATOR", "STAFF", "MANAGER", "GUEST", "", "admin"]
    for bad_role in invalid_roles:
        with pytest.raises(ValidationError):
            UserCreate(
                username="bad_user",
                email="bad@coop.local",
                full_name="Bad User",
                role=bad_role,
                password="secure_password_123",
            )


@pytest.mark.asyncio
async def test_adversarial_user_role_db_check_constraint(
    db_session: AsyncSession,
):
    """
    Challenge: Directly inserting an unauthorized role into the User table must
    violate the database check constraint ck_users_role and raise IntegrityError.
    """
    user = User(
        id=uuid.uuid4(),
        username="hacker_user",
        email="hacker@coop.local",
        full_name="Hacker",
        role="UNAUTHORIZED_ROLE",  # type: ignore[assignment]
        hashed_password=hash_password("password_123"),
        is_active=True,
    )
    db_session.add(user)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


# =============================================================================
# 5. Bootstrap Idempotency Challenge Tests
# =============================================================================


@pytest.mark.asyncio
async def test_adversarial_bootstrap_config_idempotency_after_key_updates(
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Adversarial Challenge:
    When bootstrap_config is run on a database where one or more config keys have been
    updated (resulting in multiple rows for that config_key in coop.system_config),
    does bootstrap_config execute idempotently or does it crash with MultipleResultsFound?

    This empirically challenges cli.py:
        stmt_existing = select(SystemConfig).where(SystemConfig.config_key == key)
        existing = (await session.execute(stmt_existing)).scalar_one_or_none()
    """
    # 1. Clean slate and initial bootstrap
    await db_session.execute(delete(SystemConfig))
    await db_session.commit()

    res1 = await bootstrap_config(admin_user_id=admin_user.id, session=db_session)
    assert res1["success"] is True
    assert len(res1["created"]) == 8

    # 2. Update SHARE_VALUE via config_service to create a second row (effective dating)
    await config_service.update_config(
        db_session,
        key="SHARE_VALUE",
        value="5500.00",
        effective_from=date.today() + timedelta(days=1),
        user_id=admin_user.id,
        description="Share value increase",
    )
    await db_session.commit()

    # Verify there are now 2 rows for SHARE_VALUE
    stmt_rows = select(SystemConfig).where(SystemConfig.config_key == "SHARE_VALUE")
    rows = (await db_session.execute(stmt_rows)).scalars().all()
    assert len(rows) == 2, f"Expected 2 rows for SHARE_VALUE, got {len(rows)}"

    # 3. Re-run bootstrap_config!
    # A robust, idempotent bootstrap implementation MUST succeed and skip existing keys.
    # If cli.py uses .scalar_one_or_none() without .limit(1), this WILL fail with MultipleResultsFound.
    try:
        res2 = await bootstrap_config(admin_user_id=admin_user.id, session=db_session)
        assert res2["success"] is True
        assert len(res2["created"]) == 0
        assert len(res2["skipped"]) == 8
    except MultipleResultsFound as exc:
        pytest.fail(
            f"DEFECT CONFIRMED: bootstrap_config crashed with MultipleResultsFound on re-execution! "
            f"cli.py does not handle keys with multiple effective-dated versions: {exc}"
        )


@pytest.mark.asyncio
async def test_adversarial_bootstrap_admin_when_multiple_admins_exist(
    db_session: AsyncSession,
    admin_user: User,
):
    """
    Adversarial Challenge:
    When bootstrap_admin is re-run on a system where multiple ADMIN accounts exist,
    does it safely refuse duplicate bootstrap, or does it crash with MultipleResultsFound?

    This challenges cli.py:
        stmt = select(User).where(User.role == UserRole.ADMIN)
        result = await session.execute(stmt)
        existing_admin = result.scalar_one_or_none()
    """
    # Add a second admin user
    second_admin = User(
        id=uuid.uuid4(),
        username="admin_two",
        email="admin_two@coop.local",
        full_name="Second Admin",
        role=UserRole.ADMIN,
        hashed_password=hash_password("admin_pass_two"),
        is_active=True,
    )
    db_session.add(second_admin)
    await db_session.commit()

    # Re-run bootstrap_admin
    try:
        res = await bootstrap_admin(
            username="admin_three",
            email="admin_three@coop.local",
            full_name="Third Admin",
            password="some_password_123",
            session=db_session,
        )
        assert res is False, "Expected bootstrap_admin to refuse duplicate admin creation"
    except MultipleResultsFound as exc:
        pytest.fail(
            f"DEFECT CONFIRMED: bootstrap_admin crashed with MultipleResultsFound when >1 admin exists: {exc}"
        )
