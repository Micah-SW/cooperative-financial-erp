"""
Adversarial Verification Suite for Milestone 1 Database Invariants, Migrations & Triggers.

Empirical verification harness authored by challenger_m1_2.
Tests stress-test:
1. Alembic migration chain continuity, single-head invariant, and downgrade safety.
2. Static SQL generation for upgrade and downgrade cycles on PostgreSQL dialect.
3. Enforcement of ck_users_role against fuzzing, whitespace, casing, and injection vectors.
4. Database integrity constraints on shares, members, and audit logs.
5. Foreign key RESTRICT safeguards preventing cascade deletion of share history.
6. AST and contract analysis of coop.prevent_ledger_mutation() PL/pgSQL function and triggers.
"""

import contextlib
import io
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from alembic import command
from app.core.enums import MemberStatus, UserRole
from app.core.security import hash_password
from app.models.audit_log import AuditLog
from app.models.member import Member
from app.models.share import Share
from app.models.user import User

# ==============================================================================
# 1. ALEMBIC MIGRATION CHAIN & DOWNGRADE SAFETY
# ==============================================================================

def test_alembic_chain_graph_continuity():
    """Verify Alembic migration graph is strictly linear with single head and single base."""
    alembic_cfg_path = Path(__file__).resolve().parent.parent / "alembic.ini"
    config = Config(str(alembic_cfg_path))
    script = ScriptDirectory.from_config(config)

    heads = script.get_heads()
    assert len(heads) == 1, f"Expected exactly 1 migration head, got: {heads}"
    head_rev = heads[0]
    assert head_rev in ("20261025_0001", "20261026_0001", "20261027_0001", "20261103_0001", "20261103_0002"), f"Expected head to be 20261025_0001, 20261026_0001, 20261027_0001, 20261103_0001, or 20261103_0002, got: {head_rev}"

    bases = script.get_bases()
    assert len(bases) == 1, f"Expected exactly 1 migration base, got: {bases}"
    base_rev = bases[0]
    assert base_rev == "20261020_0001", f"Expected base to be 20261020_0001, got: {base_rev}"

    # Walk from head to base
    chain = []
    curr = script.get_revision(head_rev)
    while curr is not None:
        chain.append(curr.revision)
        if curr.down_revision is None:
            break
        curr = script.get_revision(curr.down_revision)

    if head_rev == "20261103_0002":
        expected_chain = ["20261103_0002", "20261103_0001", "20261027_0001", "20261026_0001", "20261025_0001", "20261022_0001", "20261020_0001"]
    elif head_rev == "20261103_0001":
        expected_chain = ["20261103_0001", "20261027_0001", "20261026_0001", "20261025_0001", "20261022_0001", "20261020_0001"]
    elif head_rev == "20261027_0001":
        expected_chain = ["20261027_0001", "20261026_0001", "20261025_0001", "20261022_0001", "20261020_0001"]
    elif head_rev == "20261026_0001":
        expected_chain = ["20261026_0001", "20261025_0001", "20261022_0001", "20261020_0001"]
    else:
        expected_chain = ["20261025_0001", "20261022_0001", "20261020_0001"]
    assert chain == expected_chain, f"Migration chain mismatch: {chain} != {expected_chain}"

    # Verify down_revision pointers
    if head_rev == "20261103_0002":
        rev_m8 = script.get_revision("20261103_0002")
        assert rev_m8.down_revision == "20261103_0001"
        rev_m7 = script.get_revision("20261103_0001")
        assert rev_m7.down_revision == "20261027_0001"
        rev_m3 = script.get_revision("20261027_0001")
        assert rev_m3.down_revision == "20261026_0001"
        rev_m2 = script.get_revision("20261026_0001")
        assert rev_m2.down_revision == "20261025_0001"
    elif head_rev == "20261103_0001":
        rev_m7 = script.get_revision("20261103_0001")
        assert rev_m7.down_revision == "20261027_0001"
        rev_m3 = script.get_revision("20261027_0001")
        assert rev_m3.down_revision == "20261026_0001"
        rev_m2 = script.get_revision("20261026_0001")
        assert rev_m2.down_revision == "20261025_0001"
    elif head_rev == "20261027_0001":
        rev_m3 = script.get_revision("20261027_0001")
        assert rev_m3.down_revision == "20261026_0001"
        rev_m2 = script.get_revision("20261026_0001")
        assert rev_m2.down_revision == "20261025_0001"
    elif head_rev == "20261026_0001":
        rev_m2 = script.get_revision("20261026_0001")
        assert rev_m2.down_revision == "20261025_0001"

    rev_m1 = script.get_revision("20261025_0001")
    assert rev_m1.down_revision == "20261022_0001"

    rev_ch04 = script.get_revision("20261022_0001")
    assert rev_ch04.down_revision == "20261020_0001"

    rev_ch03 = script.get_revision("20261020_0001")
    assert rev_ch03.down_revision is None


def test_alembic_static_downgrade_sql_preserves_coop_schema():
    """Adversarially verify that downgrade to base does NOT drop the coop schema with CASCADE.

    Drops tables in FK-safe order and deletes version rows cleanly.
    """
    alembic_cfg_path = Path(__file__).resolve().parent.parent / "alembic.ini"
    config = Config(str(alembic_cfg_path))

    # Capture static downgrade SQL
    downgrade_buf = io.StringIO()
    with contextlib.redirect_stdout(downgrade_buf):
        command.downgrade(config, "20261025_0001:base", sql=True)
    downgrade_sql = downgrade_buf.getvalue()

    # Empirical assertions on downgrade SQL
    assert "DROP SCHEMA IF EXISTS coop CASCADE" not in downgrade_sql, (
        "VULNERABILITY DETECTED: DROP SCHEMA coop CASCADE found in downgrade SQL! "
        "This would prematurely destroy coop.alembic_version."
    )
    assert "DROP SCHEMA coop CASCADE" not in downgrade_sql
    assert "DROP SCHEMA IF EXISTS coop" not in downgrade_sql

    # Verify version table record deletion is emitted without dropping the version table
    assert "DELETE FROM coop.alembic_version WHERE coop.alembic_version.version_num = '20261020_0001'" in downgrade_sql
    assert "DROP TABLE coop.alembic_version" not in downgrade_sql

    # Verify FK dependency drop ordering in downgrade:
    # 1. shares must be dropped before members
    idx_shares_drop = downgrade_sql.find("DROP TABLE coop.shares")
    idx_members_drop = downgrade_sql.find("DROP TABLE coop.members")
    assert idx_shares_drop != -1 and idx_members_drop != -1
    assert idx_shares_drop < idx_members_drop, "coop.shares must be dropped BEFORE coop.members in downgrade"

    # 2. audit_log, system_config, and members must be dropped before users
    idx_audit_drop = downgrade_sql.find("DROP TABLE coop.audit_log")
    idx_config_drop = downgrade_sql.find("DROP TABLE coop.system_config")
    idx_users_drop = downgrade_sql.find("DROP TABLE coop.users")
    assert idx_audit_drop != -1 and idx_config_drop != -1 and idx_users_drop != -1
    assert idx_audit_drop < idx_users_drop, "coop.audit_log must be dropped BEFORE coop.users in downgrade"
    assert idx_config_drop < idx_users_drop, "coop.system_config must be dropped BEFORE coop.users in downgrade"
    assert idx_members_drop < idx_users_drop, "coop.members must be dropped BEFORE coop.users in downgrade"

    # 3. Triggers must be dropped cleanly
    assert "DROP TRIGGER IF EXISTS trg_truncate_shares ON coop.shares" in downgrade_sql
    assert "DROP TRIGGER IF EXISTS trg_immutable_shares ON coop.shares" in downgrade_sql
    assert "DROP TRIGGER IF EXISTS trg_truncate_audit_log ON coop.audit_log" in downgrade_sql
    assert "DROP TRIGGER IF EXISTS trg_immutable_audit_log ON coop.audit_log" in downgrade_sql
    assert "DROP FUNCTION IF EXISTS coop.prevent_ledger_mutation()" in downgrade_sql


def test_alembic_static_upgrade_sql_defines_truncate_and_immutability():
    """Verify upgrade static SQL creates all statement-level TRUNCATE and row-level triggers."""
    alembic_cfg_path = Path(__file__).resolve().parent.parent / "alembic.ini"
    config = Config(str(alembic_cfg_path))

    upgrade_buf = io.StringIO()
    with contextlib.redirect_stdout(upgrade_buf):
        command.upgrade(config, "head", sql=True)
    upgrade_sql = upgrade_buf.getvalue()

    # Assert prevent_ledger_mutation function definition
    assert "FUNCTION coop.prevent_ledger_mutation()" in upgrade_sql
    assert "TG_OP = 'TRUNCATE'" in upgrade_sql
    assert "cannot be truncated" in upgrade_sql
    assert "cannot be updated or deleted" in upgrade_sql

    # Assert statement-level TRUNCATE trigger on audit_log
    assert "CREATE TRIGGER trg_truncate_audit_log" in upgrade_sql
    assert "BEFORE TRUNCATE ON coop.audit_log" in upgrade_sql
    assert "FOR EACH STATEMENT EXECUTE FUNCTION coop.prevent_ledger_mutation()" in upgrade_sql

    # Assert row-level UPDATE/DELETE trigger on shares
    assert "CREATE TRIGGER trg_immutable_shares" in upgrade_sql
    assert "BEFORE UPDATE OR DELETE ON coop.shares" in upgrade_sql
    assert "FOR EACH ROW EXECUTE FUNCTION coop.prevent_ledger_mutation()" in upgrade_sql

    # Assert statement-level TRUNCATE trigger on shares
    assert "CREATE TRIGGER trg_truncate_shares" in upgrade_sql
    assert "BEFORE TRUNCATE ON coop.shares" in upgrade_sql
    assert "FOR EACH STATEMENT EXECUTE FUNCTION coop.prevent_ledger_mutation()" in upgrade_sql


# ==============================================================================
# 2. ADVERSARIAL USER ROLE CHECK CONSTRAINT (ck_users_role)
# ==============================================================================

@pytest.mark.asyncio
async def test_ck_users_role_accepts_all_expanded_canonical_roles(db_session: AsyncSession):
    """Verify that every canonical UserRole enum value is accepted by the database constraint."""
    canonical_roles = [
        UserRole.ADMIN,
        UserRole.OFFICER,
        UserRole.CASHIER,
        UserRole.AUDITOR,
        UserRole.MEMBER,
        UserRole.TREASURER,
        UserRole.VIEWER,
    ]

    for role in canonical_roles:
        u_id = uuid.uuid4()
        user = User(
            id=u_id,
            username=f"user_{role.value.lower()}_{u_id.hex[:4]}",
            email=f"{role.value.lower()}_{u_id.hex[:4]}@coop.local",
            hashed_password=hash_password("ValidPassword123!"),
            full_name=f"Test {role.value}",
            role=role,
            is_active=True,
        )
        db_session.add(user)

    await db_session.flush()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid_role",
    [
        # Case sensitivity attacks
        "admin",
        "officer",
        "cashier",
        "auditor",
        "member",
        "treasurer",
        "viewer",
        "Admin",
        "Treasurer",
        "OfFiCeR",
        # Whitespace / formatting attacks
        " ADMIN",
        "ADMIN ",
        " ADMIN ",
        "  ",
        "",
        # Unsupported / fabricated roles
        "SUPERUSER",
        "ROOT",
        "MANAGER",
        "OPERATOR",
        "GUEST",
        "SYSTEM",
        "DEVELOPER",
        "COOPERATIVE_ADMIN",
        # Injection payloads
        "ADMIN' OR '1'='1",
        "ADMIN; DROP TABLE users; --",
        "ADMIN\x00",
    ],
)
async def test_ck_users_role_rejects_adversarial_role_values(
    db_session: AsyncSession, invalid_role: str
):
    """Verify that any non-whitelisted, lowercase, whitespace-padded, or malformed role

    is rejected at the database level by the check constraint.
    """
    u_id = uuid.uuid4()
    # Execute direct SQL insert to bypass Pydantic/Enum validation and test raw DB constraint
    query = text("""
        INSERT INTO coop.users (
            id, username, email, hashed_password, full_name, role, is_active, created_at
        ) VALUES (
            :id, :username, :email, :hashed_password, :full_name, :role, :is_active, CURRENT_TIMESTAMP
        )
    """)
    params = {
        "id": u_id,
        "username": f"bad_role_{u_id.hex[:6]}",
        "email": f"bad_{u_id.hex[:6]}@coop.local",
        "hashed_password": hash_password("ValidPassword123!"),
        "full_name": "Adversarial Role Tester",
        "role": invalid_role,
        "is_active": True,
    }

    with pytest.raises((IntegrityError, DBAPIError)):
        await db_session.execute(query, params)
        await db_session.flush()

    await db_session.rollback()


@pytest.mark.asyncio
async def test_ck_users_role_rejects_mutation_to_invalid_role(db_session: AsyncSession, admin_user: User):
    """Verify that UPDATE statements cannot mutate an existing user's role to an invalid role."""
    with pytest.raises((IntegrityError, DBAPIError)):
        await db_session.execute(
            text("UPDATE coop.users SET role = 'UNAUTHORIZED' WHERE id = :id"),
            {"id": admin_user.id},
        )
        await db_session.flush()

    await db_session.rollback()


# ==============================================================================
# 3. ADVERSARIAL SHARES INVARIANTS & CONSTRAINTS
# ==============================================================================

@pytest.mark.asyncio
async def test_shares_mathematical_consistency_invariants(
    db_session: AsyncSession, admin_user: User
):
    """Verify check constraints enforce total_value = share_count * value_per_share,

    share_count >= 0, and value_per_share > 0.
    """
    admin_id = admin_user.id
    m_id = uuid.uuid4()
    member = Member(
        id=m_id,
        member_number=f"M-ADV-{m_id.hex[:4].upper()}",
        full_name="Adv Member",
        phone="+251911000111",
        date_joined=date(2024, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_id,
    )
    db_session.add(member)
    await db_session.commit()

    # Case 1: Valid Baseline (12 * 5000 = 60000)
    valid_share = Share(
        id=uuid.uuid4(),
        member_id=m_id,
        share_count=12,
        value_per_share=Decimal("5000.00"),
        total_value=Decimal("60000.00"),
        effective_date=date(2024, 1, 1),
        created_by=admin_id,
    )
    db_session.add(valid_share)
    await db_session.commit()

    # Case 2: Valid Exit Snapshot (0 * 5000 = 0)
    exit_share = Share(
        id=uuid.uuid4(),
        member_id=m_id,
        share_count=0,
        value_per_share=Decimal("5000.00"),
        total_value=Decimal("0.00"),
        effective_date=date(2024, 6, 1),
        created_by=admin_id,
    )
    db_session.add(exit_share)
    await db_session.commit()

    # Case 3: Negative share_count rejected by ck_shares_count
    with pytest.raises((IntegrityError, DBAPIError)):
        async with db_session.begin_nested():
            bad_count_share = Share(
                id=uuid.uuid4(),
                member_id=m_id,
                share_count=-1,
                value_per_share=Decimal("5000.00"),
                total_value=Decimal("-5000.00"),
                effective_date=date(2024, 7, 1),
                created_by=admin_id,
            )
            db_session.add(bad_count_share)
            await db_session.flush()

    # Case 4: Zero value_per_share rejected by ck_shares_value_per_share
    with pytest.raises((IntegrityError, DBAPIError)):
        async with db_session.begin_nested():
            zero_val_share = Share(
                id=uuid.uuid4(),
                member_id=m_id,
                share_count=10,
                value_per_share=Decimal("0.00"),
                total_value=Decimal("0.00"),
                effective_date=date(2024, 7, 1),
                created_by=admin_id,
            )
            db_session.add(zero_val_share)
            await db_session.flush()

    # Case 5: Arithmetic mismatch rejected by ck_shares_total_value
    with pytest.raises((IntegrityError, DBAPIError)):
        async with db_session.begin_nested():
            mismatch_share = Share(
                id=uuid.uuid4(),
                member_id=m_id,
                share_count=12,
                value_per_share=Decimal("5000.00"),
                total_value=Decimal("59999.99"),  # 1 cent off
                effective_date=date(2024, 7, 1),
                created_by=admin_id,
            )
            db_session.add(mismatch_share)
            await db_session.flush()


@pytest.mark.asyncio
async def test_foreign_key_safeguards_prevent_share_history_deletion(
    db_session: AsyncSession, admin_user: User
):
    """Verify that ON DELETE RESTRICT prevents deleting members or authoring users

    when share history exists.
    """
    admin_id = admin_user.id
    m_id = uuid.uuid4()
    member = Member(
        id=m_id,
        member_number=f"M-DEL-{m_id.hex[:4].upper()}",
        full_name="Delete Protected Member",
        phone="+251911222333",
        date_joined=date(2024, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=admin_id,
    )
    db_session.add(member)
    await db_session.flush()

    share = Share(
        id=uuid.uuid4(),
        member_id=m_id,
        share_count=12,
        value_per_share=Decimal("5000.00"),
        total_value=Decimal("60000.00"),
        effective_date=date(2024, 1, 1),
        created_by=admin_id,
    )
    db_session.add(share)
    await db_session.commit()

    # Attempt to delete member directly -> MUST fail due to RESTRICT FK
    with pytest.raises((IntegrityError, DBAPIError)):
        async with db_session.begin_nested():
            await db_session.execute(
                text("DELETE FROM coop.members WHERE id = :id"),
                {"id": m_id},
            )
            await db_session.flush()

    # Attempt to delete creator user directly -> MUST fail due to RESTRICT FK
    with pytest.raises((IntegrityError, DBAPIError)):
        async with db_session.begin_nested():
            await db_session.execute(
                text("DELETE FROM coop.users WHERE id = :id"),
                {"id": admin_id},
            )
            await db_session.flush()


# ==============================================================================
# 4. ADVERSARIAL AUDIT LOG & MEMBER INVARIANTS
# ==============================================================================

@pytest.mark.asyncio
async def test_audit_log_action_constraint(db_session: AsyncSession, admin_user: User):
    """Verify that ck_audit_log_action strictly rejects invalid actions."""
    # Invalid action 'PURGE'
    with pytest.raises((IntegrityError, DBAPIError)):
        audit = AuditLog(
            id=uuid.uuid4(),
            user_id=admin_user.id,
            action="PURGE",
            entity_type="Member",
            entity_id=uuid.uuid4(),
        )
        db_session.add(audit)
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_member_date_invariants(db_session: AsyncSession, admin_user: User):
    """Verify ck_members_exit_dates rejects date_exited < date_joined."""
    with pytest.raises((IntegrityError, DBAPIError)):
        member = Member(
            id=uuid.uuid4(),
            member_number=f"M-DATE-{uuid.uuid4().hex[:4].upper()}",
            full_name="Time Traveler",
            phone="+251911333444",
            date_joined=date(2024, 6, 1),
            date_exited=date(2024, 5, 31),  # Exited before joined!
            status=MemberStatus.EXITED,
            created_by=admin_user.id,
        )
        db_session.add(member)
        await db_session.flush()
    await db_session.rollback()
