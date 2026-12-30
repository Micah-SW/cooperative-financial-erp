"""
Multi-Factor Authentication (MFA / TOTP) and Single-Use Recovery Code Service.

Standards:
    - RFC 6238 TOTP (Time-Based One-Time Password)
    - RFC 4226 HOTP dynamic truncation algorithm
    - Single-use cryptographically hashed recovery codes
"""

import base64
import hashlib
import hmac
import logging
import os
import secrets
import struct
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit_service
from app.core.enums import AuditAction
from app.core.exceptions import BusinessValidationError, NotFoundError
from app.core.mfa_storage import seal, unseal
from app.core.security import hash_password, verify_password
from app.models.break_glass import UserRecoveryCode
from app.models.user import User

logger = logging.getLogger("coop_mfa")


def generate_totp_code(secret_b32: str, intervals_no: int | None = None) -> str:
    """Calculate 6-digit TOTP token per RFC 6238 using HMAC-SHA1."""
    if intervals_no is None:
        intervals_no = int(time.time()) // 30
    key = base64.b32decode(secret_b32, casefold=True)
    msg = struct.pack(">Q", intervals_no)
    h = hmac.new(key, msg, hashlib.sha1).digest()
    offset = h[19] & 15
    token = (struct.unpack(">I", h[offset : offset + 4])[0] & 0x7FFFFFFF) % 1000000
    return f"{token:06d}"


def verify_totp_code(secret_b32: str, code: str, drift: int = 1) -> bool:
    """Verify 6-digit TOTP token with +/- drift step tolerance."""
    if not secret_b32 or not code:
        return False
    curr_interval = int(time.time()) // 30
    code_str = str(code).strip()
    for delta in range(-drift, drift + 1):
        expected = generate_totp_code(secret_b32, curr_interval + delta)
        if hmac.compare_digest(expected, code_str):
            return True
    return False


class MFAService:
    """MFA management service for cooperative staff and administrators."""

    def generate_secret(self) -> str:
        """Generate a random 160-bit Base32 secret string (32 characters)."""
        random_bytes = os.urandom(20)
        return base64.b32encode(random_bytes).decode("utf-8").replace("=", "")

    def get_totp_uri(self, secret: str, account_name: str, issuer: str = "CoopERP") -> str:
        """Generate standard otpauth:// URI for authenticator applications."""
        return f"otpauth://totp/{issuer}:{account_name}?secret={secret}&issuer={issuer}&algorithm=SHA1&digits=6&period=30"

    async def setup_mfa(self, db: AsyncSession, user_id: uuid.UUID) -> dict[str, str]:
        """Generate a new provisional TOTP secret and QR URI for user enrollment."""
        stmt = select(User).where(User.id == user_id)
        res = await db.execute(stmt)
        user = res.scalars().first()
        if not user:
            raise NotFoundError("User not found")

        secret = self.generate_secret()
        uri = self.get_totp_uri(secret, user.email)
        return {
            "secret": secret,
            "otpauth_uri": uri,
        }

    async def enable_mfa(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        secret: str,
        totp_code: str,
    ) -> dict[str, Any]:
        """
        Verify the initial TOTP code, enable MFA on user profile, and issue 10 recovery codes.
        """
        stmt = select(User).where(User.id == user_id)
        res = await db.execute(stmt)
        user = res.scalars().first()
        if not user:
            raise NotFoundError("User not found")

        if user.is_mfa_enabled:
            raise BusinessValidationError("MFA is already enabled")
        if len(secret) != 32 or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567" for c in secret):
            raise BusinessValidationError("Invalid enrollment secret")
        if not verify_totp_code(secret, totp_code):
            raise BusinessValidationError("Invalid TOTP verification code. Verification failed.")

        user.totp_secret = seal(user.id, secret)
        user.is_mfa_enabled = True
        user.mfa_enrolled_at = datetime.now(UTC)

        # Generate 10 single-use recovery codes
        plaintext_codes: list[str] = []
        # Clear any existing unused recovery codes
        del_stmt = select(UserRecoveryCode).where(UserRecoveryCode.user_id == user_id)
        existing_res = await db.execute(del_stmt)
        for old_code in existing_res.scalars().all():
            await db.delete(old_code)

        for _ in range(10):
            token = f"{secrets.token_hex(4).upper()}-{secrets.token_hex(4).upper()}"
            plaintext_codes.append(token)
            rec = UserRecoveryCode(
                user_id=user_id,
                code_hash=hash_password(token),
                is_used=False,
            )
            db.add(rec)

        await audit_service.log(
            db,
            user_id=user.id,
            action=AuditAction.MFA_CHANGE,
            entity_type="User",
            entity_id=user.id,
            new_values={"is_mfa_enabled": True, "recovery_codes_issued": 10},
            business_justification="Enrolled TOTP MFA device and issued recovery codes",
        )

        return {
            "is_mfa_enabled": True,
            "recovery_codes": plaintext_codes,
            "message": "MFA enabled successfully. Store your single-use recovery codes in a secure location.",
        }

    async def verify_totp(self, db: AsyncSession, user_id: uuid.UUID, totp_code: str) -> bool:
        """Verify a TOTP challenge during login."""
        stmt = select(User).where(User.id == user_id)
        res = await db.execute(stmt)
        user = res.scalars().first()
        if not user or not user.is_mfa_enabled or not user.totp_secret:
            return False

        return verify_totp_code(unseal(user.id, user.totp_secret), totp_code)

    async def redeem_recovery_code(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        recovery_code: str,
    ) -> bool:
        """
        Redeem a single-use recovery code to bypass MFA during emergency login.
        """
        clean_code = recovery_code.strip()
        stmt = select(UserRecoveryCode).where(
            UserRecoveryCode.user_id == user_id,
            UserRecoveryCode.is_used.is_(False),
        ).with_for_update()
        res = await db.execute(stmt)
        active_codes = list(res.scalars().all())

        matched_code: UserRecoveryCode | None = None
        for code_record in active_codes:
            if verify_password(clean_code, code_record.code_hash):
                matched_code = code_record
                break

        if not matched_code:
            return False

        matched_code.is_used = True
        matched_code.used_at = datetime.now(UTC)

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.RECOVERY,
            entity_type="UserRecoveryCode",
            entity_id=matched_code.id,
            new_values={"is_used": True},
            business_justification="Single-use MFA recovery code redeemed",
        )

        return True

    async def disable_mfa(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        password: str,
    ) -> bool:
        """Disable MFA after confirming user's current password."""
        stmt = select(User).where(User.id == user_id)
        res = await db.execute(stmt)
        user = res.scalars().first()
        if not user:
            raise NotFoundError("User not found")

        if not verify_password(password, user.hashed_password):
            raise BusinessValidationError("Password verification failed")

        user.revoked_at = datetime.now(UTC)
        user.is_mfa_enabled = False
        user.totp_secret = None
        user.mfa_enrolled_at = None

        await audit_service.log(
            db,
            user_id=user.id,
            action=AuditAction.MFA_CHANGE,
            entity_type="User",
            entity_id=user.id,
            new_values={"is_mfa_enabled": False},
            business_justification="MFA disabled by user",
        )
        return True


mfa_service = MFAService()
