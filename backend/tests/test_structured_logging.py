"""
Unit and Integration Tests for Centralized Structured JSON Logging & Observability.
"""

import json
import logging
import time
from datetime import datetime

import pytest
from httpx import AsyncClient

from app.core.logging import (
    JSONLogFormatter,
    LogFloodFilter,
    sanitize_log_message,
    set_correlation_id,
    set_current_user_id,
)


def test_json_log_formatter_output():
    """Verify JSONLogFormatter emits valid, structured single-line JSON with security metadata."""
    formatter = JSONLogFormatter()
    logger = logging.getLogger("test_structured_logger")

    set_correlation_id("test-corr-uuid-1234")
    set_current_user_id("user-guid-5678")

    try:
        record = logger.makeRecord(
            name="test_logger",
            level=logging.INFO,
            fn="test_file.py",
            lno=42,
            msg="User %s logged in successfully",
            args=("admin",),
            exc_info=None,
        )
        record.client_ip = "192.168.1.100"
        record.event_type = "AUTH_LOGIN_SUCCESS"
        record.details = {"method": "password"}

        formatted = formatter.format(record)

        # Must be valid single-line JSON
        assert "\n" not in formatted
        parsed = json.loads(formatted)

        assert parsed["level"] == "INFO"
        assert parsed["logger"] == "test_logger"
        assert parsed["message"] == "User admin logged in successfully"
        assert parsed["correlation_id"] == "test-corr-uuid-1234"
        assert parsed["user_id"] == "user-guid-5678"
        assert parsed["client_ip"] == "192.168.1.100"
        assert parsed["event_type"] == "AUTH_LOGIN_SUCCESS"
        assert parsed["details"] == {"method": "password"}

        # Verify ISO timestamp parseable
        ts = datetime.fromisoformat(parsed["timestamp"])
        assert ts.tzinfo is not None
    finally:
        set_correlation_id(None)
        set_current_user_id(None)


def test_log_sanitization_crlf_and_ansi():
    """Verify CRLF injection and terminal control codes are safely sanitized."""
    # CRLF injection attempt
    forged_input = "Legitimate log message\r\n2026-11-03T10:00:00 [ERROR] Forged Admin Event: Admin grant"
    sanitized = sanitize_log_message(forged_input)
    assert "\r" not in sanitized
    assert "\n" not in sanitized
    assert "Forged Admin Event" in sanitized  # preserved as single line without line break

    # ANSI terminal code escape
    ansi_input = "\x1b[31;1mRed Alert Message\x1b[0m"
    sanitized_ansi = sanitize_log_message(ansi_input)
    assert "\x1b" not in sanitized_ansi
    assert sanitized_ansi == "Red Alert Message"


def test_log_flood_suppression():
    """Verify LogFloodFilter suppresses repetitive error bursts within window."""
    filter_ = LogFloodFilter(max_per_minute=3, window_seconds=2.0)
    logger = logging.getLogger("flood_test")

    records = [
        logger.makeRecord("flood_test", logging.ERROR, "test.py", 10, "Database timeout error", (), None)
        for _ in range(7)
    ]

    results = [filter_.filter(r) for r in records]

    # First 3 allowed, next 4 suppressed
    assert results == [True, True, True, False, False, False, False]

    # After window expiration, next record is allowed and notes suppressed count
    time.sleep(2.1)
    next_rec = logger.makeRecord("flood_test", logging.ERROR, "test.py", 10, "Database timeout error", (), None)
    assert filter_.filter(next_rec) is True
    assert "Suppressed 4 duplicate messages" in next_rec.msg


@pytest.mark.asyncio
async def test_correlation_id_middleware(client: AsyncClient):
    """
    Verify CorrelationIdMiddleware:
        1. Auto-generates X-Correlation-ID if none supplied.
        2. Preserves incoming valid X-Correlation-ID.
        3. Sanitizes and regenerates invalid / malicious X-Correlation-ID.
    """
    # 1. No correlation header provided -> auto-generated
    resp1 = await client.get("/health")
    assert resp1.status_code == 200
    cid1 = resp1.headers.get("X-Correlation-ID")
    assert cid1 is not None
    assert len(cid1) >= 16

    # 2. Valid correlation header supplied -> propagated
    custom_cid = "custom-test-correlation-id-9988"
    resp2 = await client.get("/health", headers={"X-Correlation-ID": custom_cid})
    assert resp2.status_code == 200
    assert resp2.headers.get("X-Correlation-ID") == custom_cid

    # 3. Malicious header with CRLF -> rejected and fresh UUID generated
    malicious_cid = "bad-id\r\nX-Injected: Header"
    resp3 = await client.get("/health", headers={"X-Correlation-ID": malicious_cid})
    assert resp3.status_code == 200
    cid3 = resp3.headers.get("X-Correlation-ID")
    assert cid3 is not None
    assert cid3 != malicious_cid
    assert "\r" not in cid3
