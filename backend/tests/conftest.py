"""
Test Configuration and Shared Fixtures for Chapter 03.

Provides:
- In-memory SQLite async engine with attached 'coop' schema
- Isolated database session fixture
- HTTP test client with get_db dependency override
- User factories and role-based auth token fixtures
"""

import asyncio
import os
import socket
import uuid
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
import pytest_asyncio
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine.url import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool, StaticPool

import app.models  # Register foundational models in metadata
from alembic import command
from app.core.enums import UserRole
from app.core.security import create_access_token, hash_password
from app.database import get_db
from app.main import app
from app.models.base import CoopBase
from app.models.user import User

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

DEFAULT_PG_TEST_URL = "postgresql+asyncpg://coop_user:coop_password@localhost:5432/coop_erp_live_test"
PG_TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", DEFAULT_PG_TEST_URL)


def is_postgres_available(db_url: str) -> bool:
    """Check if the target PostgreSQL database server is reachable and credentials are valid."""
    try:
        parsed = make_url(db_url)
        host = parsed.host or "localhost"
        port = parsed.port or 5432
        with socket.create_connection((host, port), timeout=1.0):
            pass

        import asyncpg

        async def _probe() -> bool:
            try:
                conn = await asyncpg.connect(
                    user=parsed.username,
                    password=parsed.password,
                    database=parsed.database or "postgres",
                    host=host,
                    port=port,
                    timeout=2.0,
                )
                await conn.close()
                return True
            except (asyncpg.PostgresError, OSError, TimeoutError):
                return False

        return asyncio.run(_probe())
    except (OSError, ValueError, TimeoutError):
        return False


def assert_database_safety(url_str: str) -> None:
    """Strictly prevent integration tests from targeting production database."""
    parsed = make_url(url_str)
    if parsed.database == "coop_erp" or (parsed.database and "test" not in parsed.database):
        raise RuntimeError(
            f"SAFETY ABORT: Integration tests cannot run against '{parsed.database}'. "
            "Target database must be a dedicated test database (e.g. 'coop_erp_live_test')."
        )



@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest_asyncio.fixture
async def test_engine():
    """Create a persistent in-memory SQLite database for the test function."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.execute(text("ATTACH DATABASE ':memory:' AS coop"))
        await conn.run_sync(CoopBase.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(CoopBase.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Provide an isolated database session for a single test."""
    session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an AsyncClient wired to the test session."""
    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def admin_user(db_session: AsyncSession) -> User:
    """Create and persist an active administrator user."""
    user = User(
        id=uuid.uuid4(),
        username="admin_test",
        email="admin_test@coop.local",
        full_name="Admin Tester",
        role=UserRole.ADMIN,
        hashed_password=hash_password("admin_pass123"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def treasurer_user(db_session: AsyncSession) -> User:
    """Create and persist an active treasurer user."""
    user = User(
        id=uuid.uuid4(),
        username="treasurer_test",
        email="treasurer_test@coop.local",
        full_name="Treasurer Tester",
        role=UserRole.TREASURER,
        hashed_password=hash_password("treasurer_pass123"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def viewer_user(db_session: AsyncSession) -> User:
    """Create and persist an active viewer user."""
    user = User(
        id=uuid.uuid4(),
        username="viewer_test",
        email="viewer_test@coop.local",
        full_name="Viewer Tester",
        role=UserRole.VIEWER,
        hashed_password=hash_password("viewer_pass123"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def admin_token(admin_user: User) -> str:
    """Return JWT access token for admin_user."""
    return create_access_token(
        {"sub": str(admin_user.id), "username": admin_user.username, "role": admin_user.role}
    )


@pytest.fixture
def treasurer_token(treasurer_user: User) -> str:
    """Return JWT access token for treasurer_user."""
    return create_access_token(
        {
            "sub": str(treasurer_user.id),
            "username": treasurer_user.username,
            "role": treasurer_user.role,
        }
    )


@pytest.fixture
def viewer_token(viewer_user: User) -> str:
    """Return JWT access token for viewer_user."""
    return create_access_token(
        {"sub": str(viewer_user.id), "username": viewer_user.username, "role": viewer_user.role}
    )


@pytest.fixture
def admin_headers(admin_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def treasurer_headers(treasurer_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {treasurer_token}"}


@pytest.fixture
def viewer_headers(viewer_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {viewer_token}"}


@pytest_asyncio.fixture
async def officer_user(db_session: AsyncSession) -> User:
    """Create and persist an active officer user."""
    user = User(
        id=uuid.uuid4(),
        username="officer_test",
        email="officer_test@coop.local",
        full_name="Officer Tester",
        role=UserRole.OFFICER,
        hashed_password=hash_password("officer_pass123"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def cashier_user(db_session: AsyncSession) -> User:
    """Create and persist an active cashier user."""
    user = User(
        id=uuid.uuid4(),
        username="cashier_test",
        email="cashier_test@coop.local",
        full_name="Cashier Tester",
        role=UserRole.CASHIER,
        hashed_password=hash_password("cashier_pass123"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def auditor_user(db_session: AsyncSession) -> User:
    """Create and persist an active auditor user."""
    user = User(
        id=uuid.uuid4(),
        username="auditor_test",
        email="auditor_test@coop.local",
        full_name="Auditor Tester",
        role=UserRole.AUDITOR,
        hashed_password=hash_password("auditor_pass123"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def member_user(db_session: AsyncSession) -> User:
    """Create and persist an active member user."""
    user = User(
        id=uuid.uuid4(),
        username="member_test",
        email="member_test@coop.local",
        full_name="Member Tester",
        role=UserRole.MEMBER,
        hashed_password=hash_password("member_pass123"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def officer_token(officer_user: User) -> str:
    return create_access_token({"sub": str(officer_user.id), "username": officer_user.username, "role": officer_user.role})


@pytest.fixture
def cashier_token(cashier_user: User) -> str:
    return create_access_token({"sub": str(cashier_user.id), "username": cashier_user.username, "role": cashier_user.role})


@pytest.fixture
def auditor_token(auditor_user: User) -> str:
    return create_access_token({"sub": str(auditor_user.id), "username": auditor_user.username, "role": auditor_user.role})


@pytest.fixture
def member_token(member_user: User) -> str:
    return create_access_token({"sub": str(member_user.id), "username": member_user.username, "role": member_user.role})


@pytest.fixture
def officer_headers(officer_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {officer_token}"}


@pytest.fixture
def cashier_headers(cashier_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {cashier_token}"}


@pytest.fixture
def auditor_headers(auditor_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {auditor_token}"}


@pytest.fixture
def member_headers(member_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {member_token}"}


@pytest_asyncio.fixture
async def seeded_accounts(db_session: AsyncSession, admin_user: User):
    """Seed canonical Chart of Accounts in the test database."""
    from app.services.ledger_service import ledger_service
    await ledger_service.bootstrap_chart_of_accounts(db_session, admin_user.id)
    await db_session.commit()


@pytest.fixture(scope="session")
def postgres_available() -> bool:

    """Session-scoped check for PostgreSQL availability."""
    return is_postgres_available(PG_TEST_DATABASE_URL)


@pytest_asyncio.fixture(scope="session")
async def pg_engine(postgres_available):
    """
    Session-scoped PostgreSQL async engine.
    Ensures schema and migrations are initialized on the test database.
    """
    if not postgres_available:
        pytest.skip("PostgreSQL is not reachable on localhost:5432. Skipping integration tests.")

    assert_database_safety(PG_TEST_DATABASE_URL)

    engine = create_async_engine(
        PG_TEST_DATABASE_URL,
        poolclass=NullPool,  # test functions run on separate event loops
        echo=False,
    )

    alembic_ini_path = Path(__file__).resolve().parent.parent / "alembic.ini"
    alembic_cfg = Config(str(alembic_ini_path))
    alembic_cfg.set_main_option("sqlalchemy.url", PG_TEST_DATABASE_URL.replace("%", "%%"))

    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

    yield engine

    await engine.dispose()


@pytest_asyncio.fixture
async def pg_session(pg_engine) -> AsyncGenerator[AsyncSession, None]:
    """
    Function-scoped PostgreSQL session using outer transaction and savepoints.
    Guarantees complete rollback of all database mutations after every test.
    """
    async with pg_engine.connect() as connection:
        outer_trans = await connection.begin()
        session = AsyncSession(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:
            yield session
        finally:
            await session.close()
            await outer_trans.rollback()


@pytest_asyncio.fixture
async def pg_client(pg_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an AsyncClient wired to the PostgreSQL test session with savepoint isolation."""
    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield pg_session

    original_overrides = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
    app.dependency_overrides.clear()
    app.dependency_overrides.update(original_overrides)




@pytest.fixture
async def rehearsal_funds(db_session, seeded_accounts, admin_user):
    from datetime import date
    from decimal import Decimal
    from app.models import Fund, Project
    rental, project, operating = [
        Fund(name="SIM "+kind,description="Fixture",fund_type=kind,current_balance=Decimal(value),is_active=True)
        for kind,value in [("RENTAL_INCOME","60000"),("PROJECT","2000000"),("OPERATING","10000")]]
    db_session.add_all([rental, project, operating])
    await db_session.flush()
    build=Project(name="SIM Mall",budget=Decimal("75000000"),start_date=date(2025,6,1),fund_id=project.id,
                  created_by=admin_user.id)
    db_session.add(build)
    await db_session.commit()
    return [str(row.id) for row in [rental,project,operating,build]]
