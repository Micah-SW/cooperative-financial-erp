"""
PostgreSQL Immutability Triggers & Constraints Verification.
Verifies prevent_ledger_mutation() enforcement against UPDATE, DELETE, and TRUNCATE.
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import MemberStatus, UserRole
from app.core.security import hash_password
from app.models.audit_log import AuditLog
from app.models.member import Member
from app.models.share import Share
from app.models.user import User

pytestmark = pytest.mark.postgres


async def _create_test_entities(session: AsyncSession):
    """Seed user, member, share, and audit log."""
    user = User(
        id=uuid.uuid4(),
        username=f"trg_user_{uuid.uuid4().hex[:6]}",
        email=f"trg_{uuid.uuid4().hex[:6]}@coop.local",
        hashed_password=hash_password("Pass123!"),
        full_name="Trigger Test User",
        role=UserRole.ADMIN,
        is_active=True,
    )
    session.add(user)
    await session.flush()

    member = Member(
        id=uuid.uuid4(),
        member_number=f"M-TRG-{uuid.uuid4().hex[:6].upper()}",
        full_name="Trigger Member",
        phone="+251911999888",
        date_joined=date(2024, 1, 1),
        status=MemberStatus.ACTIVE,
        created_by=user.id,
    )
    session.add(member)
    await session.flush()

    share = Share(
        id=uuid.uuid4(),
        member_id=member.id,
        share_count=12,
        value_per_share=Decimal("5000.00"),
        total_value=Decimal("60000.00"),
        effective_date=date(2024, 1, 1),
        created_by=user.id,
    )
    session.add(share)

    audit = AuditLog(
        id=uuid.uuid4(),
        user_id=user.id,
        action="CREATE",
        entity_type="Member",
        entity_id=member.id,
        new_values={"member_number": member.member_number},
    )
    session.add(audit)
    await session.flush()
    return user, member, share, audit


async def test_audit_log_update_prevented(pg_session: AsyncSession):
    """Verify that UPDATE on coop.audit_log raises prevent_ledger_mutation exception."""
    _, _, _, audit = await _create_test_entities(pg_session)
    with pytest.raises(DBAPIError) as exc_info:
        await pg_session.execute(
            text("UPDATE coop.audit_log SET action = 'MODIFIED' WHERE id = :id"),
            {"id": audit.id},
        )
    assert "Immutability violation" in str(exc_info.value)
    assert "restrict_violation" in str(exc_info.value) or "cannot be updated" in str(exc_info.value)


async def test_audit_log_delete_prevented(pg_session: AsyncSession):
    """Verify that DELETE on coop.audit_log raises prevent_ledger_mutation exception."""
    _, _, _, audit = await _create_test_entities(pg_session)
    with pytest.raises(DBAPIError) as exc_info:
        await pg_session.execute(
            text("DELETE FROM coop.audit_log WHERE id = :id"),
            {"id": audit.id},
        )
    assert "Immutability violation" in str(exc_info.value)


async def test_audit_log_truncate_prevented(pg_session: AsyncSession):
    """Verify that statement-level TRUNCATE on coop.audit_log is rejected by trigger."""
    await _create_test_entities(pg_session)
    with pytest.raises(DBAPIError) as exc_info:
        await pg_session.execute(text("TRUNCATE TABLE coop.audit_log"))
    assert "Immutability violation" in str(exc_info.value)


async def test_shares_update_prevented(pg_session: AsyncSession):
    """Verify that UPDATE on coop.shares is rejected by trigger."""
    _, _, share, _ = await _create_test_entities(pg_session)
    with pytest.raises(DBAPIError) as exc_info:
        await pg_session.execute(
            text("UPDATE coop.shares SET share_count = 24 WHERE id = :id"),
            {"id": share.id},
        )
    assert "Immutability violation" in str(exc_info.value)


async def test_shares_delete_prevented(pg_session: AsyncSession):
    """Verify that DELETE on coop.shares is rejected by trigger."""
    _, _, share, _ = await _create_test_entities(pg_session)
    with pytest.raises(DBAPIError) as exc_info:
        await pg_session.execute(
            text("DELETE FROM coop.shares WHERE id = :id"),
            {"id": share.id},
        )
    assert "Immutability violation" in str(exc_info.value)


async def test_shares_truncate_prevented(pg_session: AsyncSession):
    """Verify that statement-level TRUNCATE on coop.shares is rejected by trigger."""
    await _create_test_entities(pg_session)
    with pytest.raises(DBAPIError) as exc_info:
        await pg_session.execute(text("TRUNCATE TABLE coop.shares"))
    assert "Immutability violation" in str(exc_info.value)


async def test_foreign_key_restrict_on_user_and_member(pg_session: AsyncSession):
    """Verify ON DELETE RESTRICT prevents deleting users or members with share history."""
    user, member, _, _ = await _create_test_entities(pg_session)

    # Cannot delete user because member and share reference it
    with pytest.raises(DBAPIError) as exc_u:
        async with pg_session.begin_nested():
            await pg_session.execute(
                text("DELETE FROM coop.users WHERE id = :id"),
                {"id": user.id},
            )
    assert "foreign key constraint" in str(exc_u.value).lower() or "violates foreign key" in str(exc_u.value).lower()

    # Cannot delete member because share references it
    with pytest.raises(DBAPIError) as exc_m:
        async with pg_session.begin_nested():
            await pg_session.execute(
                text("DELETE FROM coop.members WHERE id = :id"),
                {"id": member.id},
            )
    assert "foreign key constraint" in str(exc_m.value).lower() or "violates foreign key" in str(exc_m.value).lower()
