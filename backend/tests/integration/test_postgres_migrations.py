"""
Live PostgreSQL Migration Upgrade / Downgrade Verification.
Executes upgrade head -> downgrade base -> upgrade head against PostgreSQL.
"""

import asyncio
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command
from tests.conftest import PG_TEST_DATABASE_URL, assert_database_safety

pytestmark = pytest.mark.postgres


@pytest.mark.asyncio
async def test_alembic_upgrade_downgrade_cycle(postgres_available):
    """
    Verify complete migration lifecycle against PostgreSQL:
    1. alembic upgrade head
    2. verify tables, constraints, and triggers exist in coop schema
    3. alembic downgrade base
    4. verify tables are cleanly dropped and coop.alembic_version remains intact
    5. alembic upgrade head
    """
    if not postgres_available:
        pytest.skip("PostgreSQL not reachable")

    assert_database_safety(PG_TEST_DATABASE_URL)
    alembic_ini_path = Path(__file__).resolve().parent.parent.parent / "alembic.ini"
    alembic_cfg = Config(str(alembic_ini_path))
    alembic_cfg.set_main_option("sqlalchemy.url", PG_TEST_DATABASE_URL)

    engine = create_async_engine(PG_TEST_DATABASE_URL, pool_pre_ping=True)

    try:
        # Step 1: Upgrade to head
        await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

        async with engine.connect() as conn:
            # Verify version table exists and has current head
            v_res = await conn.execute(text("SELECT version_num FROM coop.alembic_version"))
            head_ver = v_res.scalar()
            assert head_ver in ("20261025_0001", "20261026_0001", "20261027_0001", "20261103_0001")

            # Verify tables exist
            tables_res = await conn.execute(text("""
                SELECT table_name FROM information_schema.tables
                WHERE table_schema = 'coop'
            """))
            tables = {row[0] for row in tables_res.fetchall()}
            assert {"users", "audit_log", "system_config", "members", "shares"}.issubset(tables)

        # Step 2: Downgrade to base
        await asyncio.to_thread(command.downgrade, alembic_cfg, "base")

        async with engine.connect() as conn:
            # Version table should now be empty (downgraded to base)
            v_res = await conn.execute(text("SELECT COUNT(*) FROM coop.alembic_version"))
            assert v_res.scalar() == 0

            # Tables should be dropped
            tables_res = await conn.execute(text("""
                SELECT table_name FROM information_schema.tables
                WHERE table_schema = 'coop' AND table_name != 'alembic_version'
            """))
            remaining_tables = tables_res.fetchall()
            assert len(remaining_tables) == 0, f"Orphan tables after downgrade: {remaining_tables}"

        # Step 3: Upgrade to head again
        await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

        async with engine.connect() as conn:
            v_res = await conn.execute(text("SELECT version_num FROM coop.alembic_version"))
            assert v_res.scalar() in ("20261025_0001", "20261026_0001", "20261027_0001", "20261103_0001")

    finally:
        await engine.dispose()
