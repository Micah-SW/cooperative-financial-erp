"""
Centralized Structured JSON Logging and Correlation Tracing.

Responsibility:
    - ContextVar-backed correlation and user context propagation
    - Structured JSON log formatting with ISO-8601 UTC timestamps
    - Log injection prevention (CRLF stripping and ANSI control sequence sanitization)
    - Sliding-window log flood suppression for repetitive warnings/errors
    - CorrelationIdMiddleware for ASGI request pipeline
"""

import json
import logging
import re
import sys
import threading
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

correlation_id_ctx: ContextVar[str | None] = ContextVar("correlation_id_ctx", default=None)
current_user_id_ctx: ContextVar[str | None] = ContextVar("current_user_id_ctx", default=None)

CRLF_REGEX = re.compile(r"[\r\n]+")
ANSI_ESCAPE_REGEX = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]")
CORRELATION_ID_REGEX = re.compile(r"^[a-zA-Z0-9\-_]{1,64}$")


def get_correlation_id() -> str | None:
    """Retrieve the current request's correlation ID from context."""
    return correlation_id_ctx.get()


def set_correlation_id(cid: str | None) -> None:
    """Explicitly set the correlation ID for background tasks or tests."""
    correlation_id_ctx.set(cid)


def get_current_user_id() -> str | None:
    """Retrieve the authenticated user ID from context."""
    return current_user_id_ctx.get()


def set_current_user_id(uid: str | None) -> None:
    """Set the authenticated user ID in context."""
    current_user_id_ctx.set(uid)


def sanitize_log_message(msg: Any) -> str:
    """Sanitize message strings against CRLF log injection and terminal escape codes."""
    text = str(msg)
    text = ANSI_ESCAPE_REGEX.sub("", text)
    text = CRLF_REGEX.sub(" ", text)
    return text.strip()


class JSONLogFormatter(logging.Formatter):
    """Outputs log events as structured single-line JSON with security and tracing metadata."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.now(UTC).isoformat()
        sanitized_msg = sanitize_log_message(record.getMessage())

        cid = getattr(record, "correlation_id", None) or get_correlation_id()
        uid = getattr(record, "user_id", None) or get_current_user_id()

        log_entry: dict[str, Any] = {
            "timestamp": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "message": sanitized_msg,
            "correlation_id": cid,
            "user_id": uid,
        }

        if hasattr(record, "client_ip") and record.client_ip:
            log_entry["client_ip"] = record.client_ip
        if hasattr(record, "event_type") and record.event_type:
            log_entry["event_type"] = record.event_type
        if hasattr(record, "details") and isinstance(record.details, dict):
            log_entry["details"] = record.details
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry, separators=(",", ":"), default=str)


class LogFloodFilter(logging.Filter):
    """
    Sliding-window token bucket filter suppressing log storms.

    Suppresses repetitive warnings and errors exceeding max_per_minute within window_seconds.
    """

    def __init__(self, max_per_minute: int = 10, window_seconds: float = 60.0):
        super().__init__()
        self.max_per_minute = max_per_minute
        self.window_seconds = window_seconds
        self._event_history: dict[str, list[float]] = {}
        self._suppressed_counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno < logging.WARNING:
            return True

        sig = f"{record.name}:{record.levelname}:{record.getMessage()[:50]}"
        now = time.time()
        with self._lock:
            timestamps = [t for t in self._event_history.get(sig, []) if now - t < self.window_seconds]
            if len(timestamps) >= self.max_per_minute:
                self._suppressed_counts[sig] = self._suppressed_counts.get(sig, 0) + 1
                self._event_history[sig] = timestamps
                return False

            timestamps.append(now)
            self._event_history[sig] = timestamps
            suppressed = self._suppressed_counts.pop(sig, 0)
            if suppressed > 0:
                record.msg = f"{record.msg} [Suppressed {suppressed} duplicate messages in last {int(self.window_seconds)}s]"
            return True


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """
    HTTP Middleware extracting or generating request correlation IDs.

    Binds correlation ID to the ContextVar for transparent log attachment and returns
    X-Correlation-ID in response headers.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        raw_cid = request.headers.get("X-Correlation-ID") or request.headers.get("X-Request-ID")
        if raw_cid and CORRELATION_ID_REGEX.match(raw_cid):
            cid = raw_cid
        else:
            cid = str(uuid.uuid4())

        token = correlation_id_ctx.set(cid)
        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = cid
            return response
        finally:
            correlation_id_ctx.reset(token)


def setup_logging(level: int = logging.INFO) -> None:
    """Configure system root logger with structured JSON logging and flood protection."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONLogFormatter())
    handler.addFilter(LogFloodFilter())

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    for h in list(root_logger.handlers):
        root_logger.removeHandler(h)
    root_logger.addHandler(handler)
