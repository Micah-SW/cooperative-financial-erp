"""
System Health, Readiness, and Telemetry API Router.
Mounted at /api/v1/health.
"""

import time
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db

router = APIRouter()

# Expected head revision matching Alembic latest version
EXPECTED_MIGRATION_HEAD = "20261230_0001"


async def applied_head(db: AsyncSession) -> str | None:
    """Only the ERP schema is authoritative. Multiple heads require intervention."""
    try:
        result = await db.execute(text("SELECT version_num FROM coop.alembic_version"))
        return result.scalar_one_or_none()
    except SQLAlchemyError:
        # Missing access, an absent table or multiple heads are all unverified.
        return None


async def check_database_health(db: AsyncSession) -> tuple[bool, float, str | None, str | None]:
    """
    Ping database, measure roundtrip latency, and check current Alembic revision.
    Returns: (is_healthy, latency_ms, applied_revision, error_message)
    """
    start = time.perf_counter()
    try:
        await db.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
    except Exception:  # noqa: BLE001
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return False, latency_ms, None, "Database connectivity check failed"

    return True, latency_ms, await applied_head(db), None


@router.get("", summary="Comprehensive System Health Check")
async def get_system_health(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """
    Detailed system health status, DB latency, migration revision, and uptime telemetry.
    Publicly accessible probe for orchestrators and monitoring tools.
    """
    from app.main import get_uptime_seconds

    is_db_healthy, latency_ms, applied_rev, db_error = await check_database_health(db)
    uptime_sec = get_uptime_seconds()

    migration_status = "unknown"
    if applied_rev:
        migration_status = "up_to_date" if applied_rev == EXPECTED_MIGRATION_HEAD else "diverged"

    require_head = settings.ENVIRONMENT.lower() in ("production", "prod")
    healthy = is_db_healthy and (not require_head or migration_status == "up_to_date")
    overall_status = "healthy" if healthy else "unhealthy"

    payload: dict[str, Any] = {
        "status": overall_status,
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "uptime_seconds": uptime_sec,
        "timestamp": datetime.now(UTC).isoformat(),
        "database": {
            "status": "connected" if is_db_healthy else "disconnected",
            "latency_ms": latency_ms,
            "error": db_error,
        },
        "migration": {
            "status": migration_status,
            "current_revision": applied_rev,
            "expected_head": EXPECTED_MIGRATION_HEAD,
        },
    }

    status_code = status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=status_code, content=payload)
