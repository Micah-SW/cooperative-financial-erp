"""
Tests for System Configuration Schemas, Service, API, and Effective Dating.
"""

import uuid
from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ConfigValueType
from app.models.system_config import SystemConfig
from app.models.user import User


@pytest.fixture
async def seeded_config(db_session: AsyncSession, admin_user: User) -> SystemConfig:
    """Seed initial configuration entries with effective dates."""
    cfg = SystemConfig(
        id=uuid.uuid4(),
        config_key="SHARE_VALUE",
        config_value="5000.00",
        value_type=ConfigValueType.DECIMAL.value,
        description="Nominal value of one cooperative share in ETB",
        effective_from=date(2026, 1, 1),
        effective_to=None,
        created_by=admin_user.id,
    )
    db_session.add(cfg)

    cfg2 = SystemConfig(
        id=uuid.uuid4(),
        config_key="SHARES_PER_MEMBER",
        config_value="12",
        value_type=ConfigValueType.INTEGER.value,
        description="Number of shares held per member",
        effective_from=date(2026, 1, 1),
        effective_to=None,
        created_by=admin_user.id,
    )
    db_session.add(cfg2)

    await db_session.commit()
    await db_session.refresh(cfg)
    return cfg


@pytest.mark.asyncio
async def test_get_current_config(
    client: AsyncClient,
    admin_headers: dict[str, str],
    seeded_config: SystemConfig,
):
    """Verify listing all active config values returns currently active records."""
    response = await client.get("/api/v1/config", headers=admin_headers)
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    keys = [item["config_key"] for item in data]
    assert "SHARE_VALUE" in keys
    assert "SHARES_PER_MEMBER" in keys


@pytest.mark.asyncio
async def test_get_specific_config_key(
    client: AsyncClient,
    admin_headers: dict[str, str],
    seeded_config: SystemConfig,
):
    """Verify reading a specific configuration key."""
    response = await client.get("/api/v1/config/SHARE_VALUE", headers=admin_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["config_key"] == "SHARE_VALUE"
    assert data["config_value"] == "5000.00"
    assert data["value_type"] == "DECIMAL"
    assert data["effective_to"] is None


@pytest.mark.asyncio
async def test_update_config_with_effective_dating(
    client: AsyncClient,
    admin_headers: dict[str, str],
    seeded_config: SystemConfig,
):
    """
    Verify updating a config value closes the old record and creates a new one:
    - old record effective_to = new effective_from - 1 day
    - new record effective_from = new effective_from, effective_to = NULL
    """
    new_effective_date = date(2026, 11, 1)
    payload = {
        "config_value": "6000.00",
        "effective_from": new_effective_date.isoformat(),
        "description": "Share value increased by vote",
    }
    response = await client.put("/api/v1/config/SHARE_VALUE", json=payload, headers=admin_headers)
    assert response.status_code == 200
    new_data = response.json()
    assert new_data["config_value"] == "6000.00"
    assert new_data["effective_from"] == new_effective_date.isoformat()
    assert new_data["effective_to"] is None

    # Query history to verify effective-dating continuity
    history_res = await client.get("/api/v1/config/SHARE_VALUE/history", headers=admin_headers)
    assert history_res.status_code == 200
    history_data = history_res.json()
    assert len(history_data["history"]) == 2

    # Latest record (active)
    latest = history_data["history"][0]
    assert latest["config_value"] == "6000.00"
    assert latest["effective_from"] == "2026-11-01"
    assert latest["effective_to"] is None

    # Previous record (closed)
    previous = history_data["history"][1]
    assert previous["config_value"] == "5000.00"
    assert previous["effective_from"] == "2026-01-01"
    assert previous["effective_to"] == (new_effective_date - timedelta(days=1)).isoformat()


@pytest.mark.asyncio
async def test_config_value_type_validation(
    client: AsyncClient,
    admin_headers: dict[str, str],
    seeded_config: SystemConfig,
):
    """Verify invalid data type rejected with 422 VALIDATION_ERROR."""
    # Invalid decimal
    payload_bad_decimal = {
        "config_value": "not-a-number",
        "effective_from": "2026-12-01",
    }
    res1 = await client.put("/api/v1/config/SHARE_VALUE", json=payload_bad_decimal, headers=admin_headers)
    assert res1.status_code == 422
    assert res1.json()["detail"]["error_code"] == "VALIDATION_ERROR"

    # Invalid integer for SHARES_PER_MEMBER
    payload_bad_int = {
        "config_value": "12.5",
        "effective_from": "2026-12-01",
    }
    res2 = await client.put("/api/v1/config/SHARES_PER_MEMBER", json=payload_bad_int, headers=admin_headers)
    assert res2.status_code == 422
    assert res2.json()["detail"]["error_code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_config_effective_date_validation(
    client: AsyncClient,
    admin_headers: dict[str, str],
    seeded_config: SystemConfig,
):
    """Verify effective date cannot be on or before the current effective date."""
    # Current effective date is 2026-01-01
    payload_past_date = {
        "config_value": "5500.00",
        "effective_from": "2025-12-31",
    }
    res = await client.put("/api/v1/config/SHARE_VALUE", json=payload_past_date, headers=admin_headers)
    assert res.status_code == 422
    assert "must be strictly after" in res.json()["detail"]["message"].lower()


@pytest.mark.asyncio
async def test_future_config_not_returned_by_current_get(
    client: AsyncClient,
    admin_headers: dict[str, str],
    db_session: AsyncSession,
    admin_user: User,
):
    """Verify a future-dated configuration record is NOT returned when as_of is None."""
    future_date = date.today() + timedelta(days=30)
    future_cfg = SystemConfig(
        id=uuid.uuid4(),
        config_key="FUTURE_KEY",
        config_value="pending_value",
        value_type=ConfigValueType.STRING.value,
        description="Pending future configuration",
        effective_from=future_date,
        effective_to=None,
        created_by=admin_user.id,
    )
    db_session.add(future_cfg)
    await db_session.commit()

    # Query without as_of (defaults to today) -> must raise 404
    res = await client.get("/api/v1/config/FUTURE_KEY", headers=admin_headers)
    assert res.status_code == 404

    # Query with future as_of -> must return record
    res_future = await client.get(
        f"/api/v1/config/FUTURE_KEY?as_of={future_date.isoformat()}",
        headers=admin_headers,
    )
    assert res_future.status_code == 200
    assert res_future.json()["config_value"] == "pending_value"


@pytest.mark.asyncio
async def test_decimal_config_rejects_nan_and_infinity(
    client: AsyncClient,
    admin_headers: dict[str, str],
    seeded_config: SystemConfig,
):
    """Verify NaN and Infinity strings are rejected with 422."""
    for bad_val in ["NaN", "Infinity", "-Infinity", "nan", "inf"]:
        payload = {
            "config_value": bad_val,
            "effective_from": "2026-12-01",
        }
        res = await client.put("/api/v1/config/SHARE_VALUE", json=payload, headers=admin_headers)
        assert res.status_code in (400, 422)


@pytest.mark.asyncio
async def test_decimal_config_scale_validation(
    client: AsyncClient,
    admin_headers: dict[str, str],
    seeded_config: SystemConfig,
):
    """Verify decimal values exceeding 2 decimal places are rejected with 422."""
    for bad_scale in ["5000.123", "5000.999", "100.5555"]:
        payload = {
            "config_value": bad_scale,
            "effective_from": "2026-12-01",
        }
        res = await client.put("/api/v1/config/SHARE_VALUE", json=payload, headers=admin_headers)
        assert res.status_code in (400, 422)


@pytest.mark.asyncio
async def test_config_audit_log_records_prior_effective_to_snapshot(
    client: AsyncClient,
    admin_headers: dict[str, str],
    db_session: AsyncSession,
    seeded_config: SystemConfig,
):
    """Verify that update_config snapshots old_values (effective_to=None) before mutation."""
    from sqlalchemy import select

    from app.models.audit_log import AuditLog

    new_eff_date = date(2026, 12, 1)
    payload = {
        "config_value": "5500.00",
        "effective_from": new_eff_date.isoformat(),
        "description": "Snapshot test",
    }
    res = await client.put("/api/v1/config/SHARE_VALUE", json=payload, headers=admin_headers)
    assert res.status_code == 200

    # Query audit log
    stmt = (
        select(AuditLog)
        .where(AuditLog.entity_type == "SystemConfig")
        .order_by(AuditLog.created_at.desc())
        .limit(1)
    )
    audit = (await db_session.execute(stmt)).scalar_one_or_none()
    assert audit is not None
    # old_values["effective_to"] must be None, NOT the mutated (eff_from - 1 day)
    assert audit.old_values["effective_to"] is None
    assert audit.old_values["config_value"] == "5000.00"


@pytest.mark.asyncio
async def test_idempotent_config_bootstrap(
    db_session: AsyncSession,
    admin_user: User,
):
    """Verify bootstrap_config initializes canonical configs, keeps membership closed, and is idempotent."""
    # Clean existing configs for pure test
    from sqlalchemy import delete

    from app.cli import bootstrap_config
    await db_session.execute(delete(SystemConfig))
    await db_session.commit()

    # First run -> 8 created, 0 skipped
    res1 = await bootstrap_config(admin_user_id=admin_user.id, session=db_session)
    assert res1["success"] is True
    assert len(res1["created"]) == 8
    assert len(res1["skipped"]) == 0

    # Verify MEMBERSHIP_OPEN is false by default
    from app.services.config_service import config_service
    open_cfg = await config_service.get(db_session, "MEMBERSHIP_OPEN")
    assert open_cfg.config_value == "false"

    # Second run -> 0 created, 8 skipped
    res2 = await bootstrap_config(admin_user_id=admin_user.id, session=db_session)
    assert res2["success"] is True
    assert len(res2["created"]) == 0
    assert len(res2["skipped"]) == 8
