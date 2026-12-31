"""Configure the application login in the dedicated cooperative database."""
import asyncio
import os
import re

import asyncpg
from sqlalchemy.engine import make_url

from app.config import settings


async def provision():
    url = make_url(settings.DATABASE_URL)
    password = os.environ["RUNTIME_DB_PASSWORD"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", password) or password == url.password:
        raise ValueError("Supply an independent URL-safe runtime password of 32–128 characters.")
    conn = await asyncpg.connect(url.set(drivername="postgresql").render_as_string(hide_password=False))
    try:
        async with conn.transaction():
            if not await conn.fetchval("SELECT EXISTS(SELECT FROM pg_roles WHERE rolname='coop_app')"):
                await conn.execute("CREATE ROLE coop_app LOGIN")
            if await conn.fetchval("""SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication
                OR rolbypassrls OR EXISTS(SELECT FROM pg_auth_members WHERE member=oid_role.oid)
                FROM pg_roles oid_role WHERE rolname='coop_app'"""):
                raise RuntimeError("Unexpected privileged application role.")
            await conn.execute("ALTER ROLE coop_app PASSWORD '" + password + "'")
            await conn.execute("""
                GRANT USAGE ON SCHEMA coop TO coop_app;
                GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA coop TO coop_app;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA coop TO coop_app;
                REVOKE ALL ON coop.alembic_version FROM coop_app;
                GRANT SELECT ON coop.alembic_version TO coop_app;
                REVOKE UPDATE,DELETE ON coop.control_register,coop.audit_log,coop.journal_entries,
                    coop.journal_entry_lines FROM coop_app;
            """)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(provision())
