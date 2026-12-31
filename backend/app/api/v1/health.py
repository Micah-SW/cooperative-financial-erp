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
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db

router = APIRouter()

# Expected head revision matching Alembic latest version
EXPECTED_MIGRATION_HEAD = "20261230_0001"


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

    applied_revision = None
    try:
        # Check postgres schema coop.alembic_version first
        res = await db.execute(text("SELECT version_num FROM coop.alembic_version LIMIT 1"))
        applied_revision = res.scalar_one_or_none()
    except Exception:  # noqa: BLE001
        try:
            # Fallback to public/default alembic_version (e.g. SQLite test harness)
            res = await db.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))
            applied_revision = res.scalar_one_or_none()
        except Exception:  # noqa: BLE001
            applied_revision = None

    return True, latency_ms, applied_revision, None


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

    overall_status = "healthy" if is_db_healthy else "unhealthy"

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

    status_code = status.HTTP_200_OK if is_db_healthy else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=status_code, content=payload)
