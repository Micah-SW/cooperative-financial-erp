"""Encrypted authenticator seeds. Rotation preserves enrollment and the account binding."""
import base64
import hashlib
import uuid

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.config import settings
from app.core.exceptions import AuthenticationError


def keyring() -> MultiFernet:
    keys = [k.strip() for k in settings.MFA_KEYS.split(",") if k.strip()]
    if not keys:
        if settings.ENVIRONMENT.lower() in ("production", "prod"):
            raise RuntimeError("Configure MFA_KEYS before starting production.")
        keys = [base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())]
    return MultiFernet([Fernet(k) for k in keys])


def seal(user_id: uuid.UUID, secret: str) -> str:
    return "v1:" + keyring().encrypt(user_id.bytes + secret.encode("ascii")).decode("ascii")


def unseal(user_id: uuid.UUID, stored: str) -> str:
    if not stored.startswith("v1:"):
        return stored  # Legacy base32. The rotation command upgrades these rows.
    try:
        payload = keyring().decrypt(stored[3:].encode("ascii"))
        if payload[:16] != user_id.bytes:
            raise InvalidToken
        return payload[16:].decode("ascii")
    except InvalidToken as exc:
        raise AuthenticationError("Authenticator unavailable. Contact your administrator.") from exc
