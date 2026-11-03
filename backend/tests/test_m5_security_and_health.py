"""
Milestone 5 Verification Suite: Security, RBAC, Health Telemetry, and Production Validation.
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.audit import SENSITIVE_KEYS, sanitize_audit_dict
from app.core.enums import AuditAction
from app.models.audit_log import AuditLog
from app.models.property import Property
from app.models.user import User
from app.schemas.bank import BankAccountCreate
from app.schemas.property import RentalUnitCreate
from app.services.bank_service import bank_service
from app.services.property_service import property_service


@pytest.mark.asyncio
async def test_audit_logs_auditor_access(
    client: AsyncClient,
    auditor_headers: dict[str, str],
    member_headers: dict[str, str],
):
    """Test that AUDITOR role can read audit logs, while MEMBER role is rejected with 403."""
    res_auditor = await client.get("/api/v1/audit-logs", headers=auditor_headers)
    assert res_auditor.status_code == 200
    assert "items" in res_auditor.json()

    res_member = await client.get("/api/v1/audit-logs", headers=member_headers)
    assert res_member.status_code == 403
    assert res_member.json()["detail"]["error_code"] == "FORBIDDEN"


@pytest.mark.asyncio
async def test_reports_rbac_protection(
    client: AsyncClient,
    member_headers: dict[str, str],
    officer_headers: dict[str, str],
    auditor_headers: dict[str, str],
):
    """Test that report endpoints reject MEMBER role (403) and allow authorized roles (OFFICER, AUDITOR)."""
    endpoints = [
        "/api/v1/reports/member-compliance",
        "/api/v1/reports/trial-balance",
        "/api/v1/reports/income-statement",
    ]

    for ep in endpoints:
        # Member is forbidden
        res_member = await client.get(ep, headers=member_headers)
        assert res_member.status_code == 403, f"Endpoint {ep} should reject MEMBER"
        assert res_member.json()["detail"]["error_code"] == "FORBIDDEN"

        # Officer is allowed
        res_officer = await client.get(ep, headers=officer_headers)
        assert res_officer.status_code == 200, f"Endpoint {ep} should allow OFFICER"

        # Auditor is allowed
        res_auditor = await client.get(ep, headers=auditor_headers)
        assert res_auditor.status_code == 200, f"Endpoint {ep} should allow AUDITOR"


@pytest.mark.asyncio
async def test_transactions_rbac_protection(
    client: AsyncClient,
    member_headers: dict[str, str],
    officer_headers: dict[str, str],
):
    """Test that transaction and trial balance routes reject MEMBER role (403)."""
    # GET /transactions/trial-balance
    res_tb_member = await client.get("/api/v1/transactions/trial-balance", headers=member_headers)
    assert res_tb_member.status_code == 403
    assert res_tb_member.json()["detail"]["error_code"] == "FORBIDDEN"

    res_tb_officer = await client.get("/api/v1/transactions/trial-balance", headers=officer_headers)
    assert res_tb_officer.status_code == 200

    # GET /transactions
    res_tx_member = await client.get("/api/v1/transactions", headers=member_headers)
    assert res_tx_member.status_code == 403
    assert res_tx_member.json()["detail"]["error_code"] == "FORBIDDEN"

    res_tx_officer = await client.get("/api/v1/transactions", headers=officer_headers)
    assert res_tx_officer.status_code == 200


def test_sensitive_keys_redaction():
    """Test that SENSITIVE_KEYS contains authorization, key, refresh_token, and sanitization works."""
    assert "authorization" in SENSITIVE_KEYS
    assert "key" in SENSITIVE_KEYS
    assert "access_token" in SENSITIVE_KEYS
    assert "refresh_token" in SENSITIVE_KEYS
    assert "password" in SENSITIVE_KEYS

    payload = {
        "authorization": "Bearer token",
        "key": "api-key-123",
        "access_token": "jwt-token-456",
        "safe_data": "visible",
    }
    cleaned = sanitize_audit_dict(payload)
    assert cleaned["authorization"] == "[REDACTED]"
    assert cleaned["key"] == "[REDACTED]"
    assert cleaned["access_token"] == "[REDACTED]"
    assert cleaned["safe_data"] == "visible"


@pytest.mark.asyncio
async def test_bank_account_audit_logging(db_session: AsyncSession, admin_user: User):
    """Verify creating a bank account creates an append-only audit log entry."""
    data = BankAccountCreate(
        bank_name="Awash Bank",
        account_number=f"AW-{uuid.uuid4().hex[:8]}",
        account_holder="Women Coop Savings",
        branch="Main Branch",
    )
    acc = await bank_service.create_bank_account(
        db_session,
        data=data,
        user_id=admin_user.id,
        ip_address="10.0.0.1",
    )
    await db_session.flush()

    stmt = select(AuditLog).where(
        AuditLog.entity_type == "BankAccount",
        AuditLog.entity_id == acc.id,
    )
    log = (await db_session.execute(stmt)).scalar_one_or_none()
    assert log is not None
    assert log.action == AuditAction.CREATE.value
    assert log.user_id == admin_user.id
    assert log.new_values["bank_name"] == "Awash Bank"


@pytest.mark.asyncio
async def test_property_unit_audit_logging(db_session: AsyncSession, admin_user: User):
    """Verify creating a property unit creates an append-only audit log entry."""
    prop = Property(
        id=uuid.uuid4(),
        name="Coop Center",
        address="Merkato, Addis Ababa",
        property_type="COMMERCIAL",
        total_units=10,
        created_by=admin_user.id,
    )
    db_session.add(prop)
    await db_session.flush()

    unit_data = RentalUnitCreate(
        unit_number=f"U-{uuid.uuid4().hex[:4]}",
        unit_type="OFFICE",
        monthly_rent=Decimal("4500.00"),
        tenant_name="Almaz Fikre",
    )
    unit = await property_service.create_unit(
        db_session,
        property_id=prop.id,
        data=unit_data,
        user_id=admin_user.id,
        ip_address="10.0.0.1",
    )
    await db_session.flush()

    stmt = select(AuditLog).where(
        AuditLog.entity_type == "RentalUnit",
        AuditLog.entity_id == unit.id,
    )
    log = (await db_session.execute(stmt)).scalar_one_or_none()
    assert log is not None
    assert log.action == AuditAction.CREATE.value
    assert log.user_id == admin_user.id
    assert log.new_values["tenant_name"] == "Almaz Fikre"


@pytest.mark.asyncio
async def test_health_endpoints_telemetry(client: AsyncClient):
    """Verify both /health and /api/v1/health return healthy status with required telemetry."""
    # Root /health
    res_root = await client.get("/health")
    assert res_root.status_code == 200
    data_root = res_root.json()
    assert data_root["status"] == "healthy"
    assert data_root["app"] == settings.APP_NAME
    assert data_root["version"] == settings.APP_VERSION
    assert "uptime_seconds" in data_root

    # /api/v1/health
    res_v1 = await client.get("/api/v1/health")
    assert res_v1.status_code == 200
    data_v1 = res_v1.json()
    assert data_v1["status"] == "healthy"
    assert data_v1["environment"] == settings.ENVIRONMENT
    assert data_v1["database"]["status"] == "connected"
    assert "latency_ms" in data_v1["database"]
    assert "migration" in data_v1
    assert "timestamp" in data_v1


def test_production_environment_validation():
    """Verify validate_production_settings() enforces strict production constraints."""
    # Test weak secret key rejection
    s1 = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "dev-secret-key",
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://user:pass@host:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError, match="SECRET_KEY must be a cryptographically secure string"):
        s1.validate_production_settings()

    # Test DEBUG=True rejection
    s2 = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "x" * 32,
            "DEBUG": True,
            "DATABASE_URL": "postgresql+asyncpg://user:pass@host:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError, match="DEBUG mode cannot be enabled in production"):
        s2.validate_production_settings()

    # Test default development credentials rejection
    s3 = settings.model_copy(
        update={
            "ENVIRONMENT": "production",
            "SECRET_KEY": "x" * 32,
            "DEBUG": False,
            "DATABASE_URL": "postgresql+asyncpg://coop_user:coop_password@localhost:5432/coop_erp",
        }
    )
    with pytest.raises(ValueError, match="Default development credentials or localhost detected"):
        s3.validate_production_settings()
