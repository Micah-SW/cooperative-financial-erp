"""Offline recovery checks. Print counts and a comparison digest, never document content."""

import asyncio
import hashlib
import json
import os
import sys
import time
from urllib.request import Request, urlopen

from sqlalchemy import select, text

from app.database import async_session_factory
from app.models import DocumentVault, User
from app.services.document_vault_service import document_vault_service


async def verify():
    async with async_session_factory() as db:
        admin = await db.scalar(select(User).where(User.is_active.is_(True), User.role == "ADMIN"))
        if not admin:
            raise RuntimeError("Recovery needs an active administrator")
        docs = list(await db.scalars(select(DocumentVault.id).order_by(DocumentVault.id)))
        if not docs:
            raise RuntimeError("Recovery rehearsal requires a test document")
        for doc in docs:
            await document_vault_service.retrieve_document(db, doc, admin)
        tables = await db.scalars(
            text("""
            SELECT quote_ident(tablename) FROM pg_tables
            WHERE schemaname='coop' AND tablename <> 'alembic_version'
            ORDER BY tablename
        """)
        )
        digest = hashlib.sha256()
        count = 0
        for name in tables:
            digest.update(name.encode())
            # Identifiers are quoted by PostgreSQL. Sort each table independently of physical order.
            rows = await db.stream_scalars(
                text(f"SELECT to_jsonb(t)::text AS data FROM coop.{name} AS t ORDER BY 1")
            )
            async for row in rows:
                digest.update(row.encode())
                count += 1
        print(
            "RECOVERY "
            + json.dumps({"rows": count, "documents": len(docs), "digest": digest.hexdigest()})
        )


def smoke(doc):
    """Exercise a restarted disposable API on container loopback only."""
    if os.getenv("COOP_DISPOSABLE") != "yes":
        raise RuntimeError("Smoke check is limited to the disposable fixture")
    base = "http://127.0.0.1:8000"
    for _ in range(60):
        try:
            with urlopen(base + "/ready", timeout=3) as response:
                if json.load(response)["status"] == "ready":
                    break
        except OSError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("Recovered API did not become ready")
    with urlopen(base + "/api/v1/health", timeout=5) as response:
        if json.load(response)["migration"]["status"] != "up_to_date":
            raise RuntimeError("Unexpected schema after restore")
    credentials = {"username": "admin", "password": os.environ["BOOTSTRAP_ADMIN_PASSWORD"]}
    request = Request(
        base + "/api/v1/auth/login",
        data=json.dumps(credentials).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=15) as response:
        token = json.load(response)["access_token"]
    request = Request(
        f"{base}/api/v1/vault/{doc.id}/download", headers={"Authorization": "Bearer " + token}
    )
    with urlopen(request, timeout=10) as response:
        if hashlib.sha256(response.read()).hexdigest() != doc.sha256_checksum:
            raise RuntimeError("Recovered download differs")
    print("Restored API login and authenticated download verified")


async def check_api():
    async with async_session_factory() as db:
        doc = await db.scalar(select(DocumentVault))
        await asyncio.to_thread(smoke, doc)


if __name__ == "__main__":
    asyncio.run(check_api() if "--smoke" in sys.argv else verify())
