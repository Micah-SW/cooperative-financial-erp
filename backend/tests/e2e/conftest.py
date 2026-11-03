"""
E2E Test Configuration and Opaque Fixtures.

Supports:
- Dual-mode execution: ASGI in-process (default) vs Live HTTP server (via TEST_API_URL)
- Clean, disposable database environment
- Pure opaque HTTP-level testing fixtures
- Multi-role authentication tokens and headers (ADMIN, TREASURER/OFFICER, CASHIER, AUDITOR, VIEWER/MEMBER)
- Automated configuration bootstrap fixture
- Pytest marker registration for 4 Tiers and Milestones M1-M5
"""

import os
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, date, datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # Register all models in metadata
from app.core.enums import ConfigValueType, UserRole
from app.core.security import create_access_token, hash_password
from app.database import get_db
from app.main import app
from app.models.base import CoopBase
from app.models.system_config import SystemConfig
from app.models.user import User

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
TEST_API_URL = os.getenv("TEST_API_URL", None)


def pytest_configure(config):
    """Register custom markers for tiers and milestones."""
    config.addinivalue_line("markers", "tier1: Tier 1 Feature Coverage tests")
    config.addinivalue_line("markers", "tier2: Tier 2 Boundary & Corner Case tests")
    config.addinivalue_line("markers", "tier3: Tier 3 Cross-Feature Combination tests")
    config.addinivalue_line("markers", "tier4: Tier 4 Real-World Operational Scenario tests")
    config.addinivalue_line("markers", "m1: Milestone 1 Foundation & RBAC tests")
    config.addinivalue_line("markers", "m2: Milestone 2 Double-Entry Ledger tests")
    config.addinivalue_line("markers", "m3: Milestone 3 Operational Workflows tests")
    config.addinivalue_line("markers", "m4: Milestone 4 Frontend & Reports tests")
    config.addinivalue_line("markers", "m5: Milestone 5 Security, Audit & Production tests")


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest_asyncio.fixture
async def e2e_engine():
    """Create a persistent in-memory or disposable PostgreSQL engine for E2E testing."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False} if "sqlite" in TEST_DATABASE_URL else {},
        poolclass=StaticPool if "sqlite" in TEST_DATABASE_URL else None,
    )
    async with engine.begin() as conn:
        if "sqlite" in TEST_DATABASE_URL:
            await conn.execute(text("ATTACH DATABASE ':memory:' AS coop"))
        await conn.run_sync(CoopBase.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(CoopBase.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(e2e_engine) -> AsyncGenerator[AsyncSession, None]:
    """Provide an isolated database session for a single E2E test."""
    session_factory = async_sessionmaker(
        bind=e2e_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """
    Provide an AsyncClient for opaque-box E2E testing.
    If TEST_API_URL is configured, connects over HTTP to the running server.
    Otherwise, wires via ASGITransport to the in-process FastAPI application.
    """
    if TEST_API_URL:
        async with AsyncClient(base_url=TEST_API_URL, timeout=30.0) as ac:
            yield ac
    else:
        async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
            yield db_session

        app.dependency_overrides[get_db] = override_get_db
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as ac:
            yield ac
        app.dependency_overrides.clear()


# -----------------------------------------------------------------------------
# User Account & Authentication Fixtures (All Roles)
# -----------------------------------------------------------------------------


@pytest_asyncio.fixture
async def admin_user(db_session: AsyncSession) -> User:
    """Create and persist an active administrator user."""
    user = User(
        id=uuid.uuid4(),
        username=f"admin_{uuid.uuid4().hex[:6]}",
        email=f"admin_{uuid.uuid4().hex[:6]}@coop.local",
        full_name="System Administrator",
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
        username=f"treasurer_{uuid.uuid4().hex[:6]}",
        email=f"treasurer_{uuid.uuid4().hex[:6]}@coop.local",
        full_name="Coop Chief Treasurer",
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
        username=f"viewer_{uuid.uuid4().hex[:6]}",
        email=f"viewer_{uuid.uuid4().hex[:6]}@coop.local",
        full_name="General Member Viewer",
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
        {"sub": str(treasurer_user.id), "username": treasurer_user.username, "role": treasurer_user.role}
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
def officer_headers(treasurer_headers: dict[str, str]) -> dict[str, str]:
    return treasurer_headers


@pytest.fixture
def viewer_headers(viewer_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {viewer_token}"}


@pytest.fixture
def member_headers(viewer_headers: dict[str, str]) -> dict[str, str]:
    return viewer_headers


# -----------------------------------------------------------------------------
# Configuration Bootstrap Fixture
# -----------------------------------------------------------------------------


@pytest_asyncio.fixture
async def bootstrap_config(db_session: AsyncSession, admin_user: User) -> dict[str, str]:
    """
    Seed canonical system configuration settings:
    - MEMBERSHIP_OPEN = true
    - SHARE_VALUE = 5000.00
    - SHARES_PER_MEMBER = 12
    - MEMBER_CONTRIBUTION_AMOUNT = 300.00
    - OPERATING_CONTRIBUTION_AMOUNT = 50.00
    - COOPERATIVE_NAME = Ethiopian Women's Cooperative Union
    - CURRENCY_CODE = ETB
    """
    configs = [
        ("MEMBERSHIP_OPEN", "true", ConfigValueType.BOOLEAN, "Allow new member registration"),
        ("SHARE_VALUE", "5000.00", ConfigValueType.DECIMAL, "Price per cooperative share"),
        ("SHARES_PER_MEMBER", "12", ConfigValueType.INTEGER, "Baseline shares per admitted member"),
        ("MEMBER_CONTRIBUTION_AMOUNT", "300.00", ConfigValueType.DECIMAL, "Monthly member equity/project contribution"),
        ("OPERATING_CONTRIBUTION_AMOUNT", "50.00", ConfigValueType.DECIMAL, "Monthly operating expense contribution"),
        ("COOPERATIVE_NAME", "Ethiopian Women's Cooperative Union", ConfigValueType.STRING, "Official cooperative legal entity name"),
        ("CURRENCY_CODE", "ETB", ConfigValueType.STRING, "Ethiopian Birr"),
    ]

    config_dict = {}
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
        config_dict[key] = val

    await db_session.commit()

    from app.services.ledger_service import ledger_service
    await ledger_service.bootstrap_chart_of_accounts(db_session, admin_user.id)
    await db_session.commit()

    return config_dict



# -----------------------------------------------------------------------------
# Helper Utilities for E2E Tests
# -----------------------------------------------------------------------------


def unique_member_code(prefix: str = "MEM") -> str:
    """Generate a unique member number for test isolation."""
    return f"{prefix}-{uuid.uuid4().hex[:6].upper()}"


def unique_bank_ref(prefix: str = "TXN") -> str:
    """Generate a unique bank deposit reference."""
    return f"{prefix}-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
