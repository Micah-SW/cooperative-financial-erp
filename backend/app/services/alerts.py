"""Deliver daily control summaries to an operator-configured HTTPS receiver."""

import asyncio
import json
import logging
import os
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

from sqlalchemy import select, text

from app.models import Control
from app.services.controls import record

logger = logging.getLogger(__name__)


def send(url, payload, key):
    target = urlsplit(url)
    if (
        target.scheme != "https"
        or not target.hostname
        or target.username
        or target.password
        or target.fragment
    ):
        raise ValueError("Invalid HTTPS destination")
    connection = HTTPSConnection(target.hostname, target.port or 443, timeout=5)
    headers = {"Content-Type": "application/json", "Idempotency-Key": key}
    token = os.getenv("ERP_ALERT_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        path = (target.path or "/") + ("?" + target.query if target.query else "")
        connection.request("POST", path, json.dumps(payload).encode(), headers)
        return 200 <= connection.getresponse().status < 300
    finally:
        connection.close()


async def deliver(db):
    url = os.getenv("ERP_ALERT_URL")
    if not url:
        return "Disabled"
    if db.get_bind().dialect.name == "postgresql" and not await db.scalar(
        text("SELECT pg_try_advisory_xact_lock(4172,2)")
    ):
        return "Another worker active"
    # Delivery markers have a separate namespace from the immutable daily report.
    from sqlalchemy.orm import aliased

    marker = aliased(Control)
    pending = (
        select(Control)
        .where(
            Control.kind == "assurance",
            ~select(marker.id).where(marker.key == "sent/" + Control.key).exists(),
        )
        .order_by(Control.through.desc())
        .limit(5)
    )
    for row in list(await db.scalars(pending)):
        report = row.payload
        failures = [k for k, v in report["checks"].items() if v != "PASS"]
        counts = {k: v for k, v in report["issues"].items() if v}
        payload = {
            "day": report["day"],
            "failed_checks": failures,
            "issue_counts": counts,
            "status": "attention" if failures or counts else "clear",
        }
        try:
            ok = await asyncio.to_thread(send, url, payload, str(row.id))
        except (OSError, HTTPException, ValueError, OverflowError):
            ok = False
        if not ok:
            logger.warning("Daily controls delivery failed. Retrying on next worker cycle.")
            await record(db, "alert_failed", None, {"day": report["day"]})
            return "Retry pending"
        await record(db, "alert_sent", None, payload, "sent/" + row.key, row.through)
