"""Rotate enrollment encryption using the configured key ring without printing seeds."""
import asyncio

from sqlalchemy import select

from app.core.mfa_storage import keyring, seal, unseal
from app.database import async_session_factory
from app.models.user import User


async def rotate():
    keyring()
    async with async_session_factory() as db, db.begin():
        users = list(await db.scalars(select(User).where(User.totp_secret.is_not(None)).with_for_update()))
        for user in users:
            user.totp_secret = seal(user.id, unseal(user.id, user.totp_secret))
    print(f"Updated {len(users)} enrollments.")


if __name__ == "__main__":
    asyncio.run(rotate())
