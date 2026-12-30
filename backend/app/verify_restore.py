"""Run both consistency checks against the exact target passed to psql."""
import asyncio
import os
import sys

from sqlalchemy.engine import URL


async def check():
    from app.cli import cli_verify_audit, cli_verify_ledger
    from app.database import engine

    try:
        audit_ok = await cli_verify_audit()
        ledger_ok = await cli_verify_ledger()
        return audit_ok and ledger_ok
    finally:
        await engine.dispose()


if __name__ == "__main__":
    host, port, user, database = sys.argv[1:]
    os.environ["DATABASE_URL"] = URL.create(
        "postgresql+asyncpg", username=user, password=os.environ.get("PGPASSWORD"),
        host=host, port=int(port), database=database,
    ).render_as_string(hide_password=False)
    raise SystemExit(0 if asyncio.run(check()) else 1)
