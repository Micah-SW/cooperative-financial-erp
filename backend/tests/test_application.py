"""
Tests for Application Lifecycle, Health, Readiness, and Centralized Error Handling.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from jose import jwt

from app.config import settings
from app.main import app


@pytest.mark.asyncio
async def test_application_metadata():
    """Verify application title, version, and documentation endpoints."""
    assert app.title == settings.APP_NAME
    assert app.version == "0.1.0"


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient):
    """Verify liveness probe returns healthy status."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["app"] == settings.APP_NAME
    assert data["version"] == "0.1.0"


@pytest.mark.asyncio
async def test_readiness_endpoint_success(client: AsyncClient):
    """Verify readiness probe returns connected when database is responsive."""
    response = await client.get("/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["database"] == "connected"

    # Also test /readiness alias
    response_alias = await client.get("/readiness")
    assert response_alias.status_code == 200
    assert response_alias.json()["status"] == "ready"


@pytest.mark.asyncio
async def test_not_found_error_envelope(client: AsyncClient, admin_headers: dict[str, str]):
    """Verify NotFoundError produces standard error envelope with 404."""
    # Query non-existent user
    non_existent_id = "00000000-0000-0000-0000-000000000000"
    response = await client.get(f"/api/v1/users/{non_existent_id}", headers=admin_headers)
    assert response.status_code == 404
    data = response.json()
    assert "detail" in data
    assert data["detail"]["error_code"] == "NOT_FOUND"
    assert "not found" in data["detail"]["message"].lower()


@pytest.mark.asyncio
async def test_request_validation_error_envelope(client: AsyncClient, admin_headers: dict[str, str]):
    """Verify RequestValidationError produces standard error envelope with 422 and field_errors."""
    # Send empty body to user creation
    response = await client.post("/api/v1/users", json={}, headers=admin_headers)
    assert response.status_code == 422
    data = response.json()
    assert "detail" in data
    assert data["detail"]["error_code"] == "VALIDATION_ERROR"
    assert "field_errors" in data["detail"]
    assert len(data["detail"]["field_errors"]) > 0


@pytest.mark.asyncio
async def test_unauthenticated_request_envelope(client: AsyncClient):
    """Verify missing bearer token produces 401 UNAUTHORIZED standard envelope."""
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    data = response.json()
    assert "detail" in data
    assert data["detail"]["error_code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_unauthorized_role_request_envelope(client: AsyncClient, viewer_headers: dict[str, str]):
    """Verify insufficient role permissions produces 403 FORBIDDEN standard envelope."""
    response = await client.get("/api/v1/users", headers=viewer_headers)
    assert response.status_code == 403
    data = response.json()
    assert "detail" in data
    assert data["detail"]["error_code"] == "FORBIDDEN"


@pytest.mark.asyncio
async def test_invalid_role_token_returns_401_not_500(client: AsyncClient):
    """
    Test SEC-04:
    Verify sending a signed token with an invalid/unsupported role claim
    returns HTTP 401 UNAUTHORIZED rather than an unhandled 500 error.
    """
    invalid_token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "username": "attacker",
            "role": "SUPERUSER_ROLE",
            "exp": int((datetime.now(UTC) + timedelta(minutes=15)).timestamp()),
        },
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    headers = {"Authorization": f"Bearer {invalid_token}"}
    response = await client.get("/api/v1/auth/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"]["error_code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_detailed_health_endpoint(client: AsyncClient):
    """Verify comprehensive health telemetry endpoint at /api/v1/health."""
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["app"] == settings.APP_NAME
    assert data["version"] == settings.APP_VERSION
    assert "environment" in data
    assert "uptime_seconds" in data
    assert isinstance(data["uptime_seconds"], (int, float))
    assert data["database"]["status"] == "connected"
    assert "latency_ms" in data["database"]
    assert "migration" in data


def test_production_config_validation():
    """Verify Settings.validate_production_settings() rejects insecure settings in production."""
    # Production with default/short secret key must fail
    bad_secret_settings = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "short-secret",
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://prod_user:prod_pass@proddb:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError, match="SECRET_KEY must be a cryptographically secure string"):
        bad_secret_settings.validate_production_settings()

    # Production with DEBUG=True must fail
    debug_prod_settings = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "a" * 32,
            "DEBUG": True,
            "DATABASE_URL": "postgresql+asyncpg://prod_user:prod_pass@proddb:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError, match="DEBUG mode cannot be enabled in production"):
        debug_prod_settings.validate_production_settings()

    # Production with default development credentials in DATABASE_URL must fail
    default_db_settings = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "a" * 32,
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://coop_user:coop_password@localhost:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError, match="Default development credentials or localhost"):
        default_db_settings.validate_production_settings()

    # Valid production settings pass without error
    valid_prod_settings = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "cryptographically-secure-key-32chars!",
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://coop_prod:StrongProdPass456!@db-prod.internal:5432/coop_erp",
        }
    )
    valid_prod_settings.validate_production_settings()


@pytest.mark.asyncio
async def test_production_readiness_requires_current_schema(client, db_session, monkeypatch):
    from sqlalchemy import text

    from app.api.v1.health import EXPECTED_MIGRATION_HEAD
    from app.config import settings

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    await db_session.execute(text("CREATE TABLE coop.alembic_version (version_num TEXT)"))

    async def check_schema(code, state):
        ready = await client.get("/ready")
        assert ready.status_code == code
        assert ready.json()["database"] == "connected"
        response = await client.get("/api/v1/health")
        assert response.status_code == code
        assert response.json()["migration"]["status"] == state
        assert response.json()["database"]["status"] == "connected"

    await check_schema(503, "unknown")
    await db_session.execute(text("INSERT INTO coop.alembic_version VALUES ('stale')"))
    await check_schema(503, "diverged")
    await db_session.execute(text("UPDATE coop.alembic_version SET version_num = :head"),
                             {"head": EXPECTED_MIGRATION_HEAD})
    await check_schema(200, "up_to_date")
    await db_session.execute(text("INSERT INTO coop.alembic_version VALUES ('second-head')"))
    await check_schema(503, "unknown")
