"""
Adversarial Stress Test Suite for Milestone 5: Health Telemetry & Production Validation.
Authored by challenger_m5_1.
"""

from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import OperationalError

from app.config import settings
from app.main import app


@pytest.mark.asyncio
async def test_health_telemetry_healthy_invariants(client: AsyncClient):
    """
    Stress-test /api/v1/health and /health under healthy DB conditions:
    - Status code 200 OK
    - /health contains status='healthy', uptime_seconds >= 0, app name, version
    - /api/v1/health contains database.status='connected', latency_ms >= 0, uptime_seconds >= 0
    - timestamp is in valid ISO-8601 UTC format
    """
    # 1. Root /health
    res_root = await client.get("/health")
    assert res_root.status_code == 200
    data_root = res_root.json()
    assert data_root["status"] == "healthy"
    assert data_root["app"] == settings.APP_NAME
    assert data_root["version"] == settings.APP_VERSION
    assert isinstance(data_root["uptime_seconds"], (int, float))
    assert data_root["uptime_seconds"] >= 0.0

    # 2. /api/v1/health
    res_v1 = await client.get("/api/v1/health")
    assert res_v1.status_code == 200
    data_v1 = res_v1.json()
    assert data_v1["status"] == "healthy"
    assert data_v1["app"] == settings.APP_NAME
    assert data_v1["version"] == settings.APP_VERSION
    assert data_v1["environment"] == settings.ENVIRONMENT

    # Database telemetry assertions
    db_telemetry = data_v1["database"]
    assert db_telemetry["status"] == "connected"
    assert isinstance(db_telemetry["latency_ms"], (int, float))
    assert db_telemetry["latency_ms"] >= 0.0
    assert db_telemetry["error"] is None

    # Uptime assertions
    assert isinstance(data_v1["uptime_seconds"], (int, float))
    assert data_v1["uptime_seconds"] >= 0.0

    # Timestamp assertions: valid ISO-8601 and UTC timezone
    ts_str = data_v1["timestamp"]
    assert ts_str is not None
    parsed_ts = datetime.fromisoformat(ts_str)
    assert parsed_ts.tzinfo is not None
    # UTC offset must be zero
    assert parsed_ts.utcoffset().total_seconds() == 0


@pytest.mark.asyncio
async def test_health_telemetry_database_failure(client: AsyncClient):
    """
    Stress-test /api/v1/health and /ready when the database is unreachable:
    - Must gracefully catch exception
    - Must return HTTP 503 Service Unavailable
    - Payload status must be 'unhealthy'
    - database.status must be 'disconnected'
    - database.error must be populated
    - latency_ms must still be >= 0.0
    """
    with patch("app.api.v1.health.check_database_health") as mock_health:
        mock_health.return_value = (
            False,
            12.34,
            None,
            "OperationalError: connection to server failed: Connection refused",
        )

        res = await client.get("/api/v1/health")
        assert res.status_code == 503
        data = res.json()
        assert data["status"] == "unhealthy"
        assert data["database"]["status"] == "disconnected"
        assert data["database"]["latency_ms"] == 12.34
        assert "Connection refused" in data["database"]["error"]
        assert isinstance(data["uptime_seconds"], (int, float))
        assert data["uptime_seconds"] >= 0.0

        # Timestamp must still be valid ISO-8601 UTC
        parsed_ts = datetime.fromisoformat(data["timestamp"])
        assert parsed_ts.utcoffset().total_seconds() == 0


@pytest.mark.asyncio
async def test_readiness_probe_database_failure(client: AsyncClient):
    """
    Stress-test /ready when the database connection fails:
    - Must return HTTP 503 Service Unavailable
    - Must not crash unhandled (500)
    """
    from app.database import get_db

    mock_session = AsyncMock()
    mock_session.execute.side_effect = OperationalError("connection refused", {}, None)

    async def _fake_db():
        yield mock_session

    app.dependency_overrides[get_db] = _fake_db
    try:
        res = await client.get("/ready")
        assert res.status_code == 503
        data = res.json()
        assert data["status"] == "not_ready"
        assert data["database"] == "disconnected"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_production_settings_valid():
    """Verify that valid production settings pass cleanly without raising any exception."""
    valid_prod = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "f4a8b79c3d2e105849673a2b1c0d9e8f4a8b79c3d2e10584",
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://app_user:StrongPass_12345@postgres.prod.internal:5432/coop_erp",
        }
    )
    # Should not raise any exception
    valid_prod.validate_production_settings()


def test_production_settings_non_production_environments_permissive():
    """Verify that development/staging/test allow default credentials and DEBUG=True."""
    for env in ["development", "staging", "test"]:
        dev_settings = settings.model_copy(
            update={
                "ENVIRONMENT": env,
                "SECRET_KEY": "short",
                "DEBUG": True,
                "DATABASE_URL": "postgresql+asyncpg://coop_user:coop_password@localhost:5432/coop_erp",
            }
        )
        dev_settings.validate_production_settings()


def test_production_settings_secret_key_rejections():
    """
    Verify that in production:
    - Default key raises exception
    - Insecure substring raises exception
    - Key < 32 characters raises exception
    """
    insecure_keys = [
        "change-me-to-a-real-secret-key",
        "change-me-in-production",
        "secret",
        "dev-secret-key",
        "too-short",
        "1234567890123456789012345678901",  # 31 chars
    ]
    for key in insecure_keys:
        s = settings.model_copy(
            update={
                "ENVIRONMENT": "production",
                "SECRET_KEY": key,
                "DEBUG": False,
                "DATABASE_URL": "postgresql+asyncpg://prod_user:StrongProdPass@db.prod.internal:5432/coop_erp",
            }
        )
        with pytest.raises(ValueError):
            s.validate_production_settings()


def test_production_settings_debug_true_rejection():
    """Verify that DEBUG=True in production raises an exception."""
    s = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "a" * 32,
            "DEBUG": True,
            "DATABASE_URL": "postgresql+asyncpg://prod_user:StrongProdPass@db.prod.internal:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError):
        s.validate_production_settings()


def test_production_settings_database_url_localhost_rejection():
    """Verify that localhost in DATABASE_URL in production raises an exception."""
    s = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "f4a8b79c3d2e105849673a2b1c0d9e8f4a8b79c3d2e10584",
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://prod_user:StrongProdPass@localhost:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError):
        s.validate_production_settings()


# -----------------------------------------------------------------------------
# Regression Tests for Production Settings Security Validation
# -----------------------------------------------------------------------------


def test_production_settings_raises_value_error():
    """Verify that validate_production_settings() raises ValueError on invalid configuration."""
    s = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "too-short",
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://prod_user:StrongPass@db.prod.internal:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError) as exc_info:
        s.validate_production_settings()

    assert exc_info.type is ValueError


def test_production_settings_database_url_postgres_postgres_rejected():
    """Verify default credentials postgres:postgres in DATABASE_URL are rejected with ValueError."""
    s = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "f4a8b79c3d2e105849673a2b1c0d9e8f4a8b79c3d2e10584",
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://postgres:postgres@db.prod.internal:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError, match="Default development credentials or localhost detected"):
        s.validate_production_settings()


def test_production_settings_database_url_127_0_0_1_rejected():
    """Verify loopback IP 127.0.0.1 in DATABASE_URL is rejected with ValueError."""
    s = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "f4a8b79c3d2e105849673a2b1c0d9e8f4a8b79c3d2e10584",
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://prod_user:StrongPass@127.0.0.1:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError, match="Default development credentials or localhost detected"):
        s.validate_production_settings()


def test_production_settings_no_false_positive_on_strong_key_with_secret_word():
    """
    Verify that a strong, 64-character production passphrase containing the word 'secret'
    is accepted without error.
    """
    s = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "my_jwt_production_secret_key_which_is_64_characters_long_1234567890",
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://prod_user:StrongPass@db.prod.internal:5432/coop_erp",
        }
    )
    # Must succeed cleanly without raising an exception
    s.validate_production_settings()
