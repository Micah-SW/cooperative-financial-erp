"""
Multi-Factor Authentication (MFA / TOTP) API Router.

Endpoints:
    POST /auth/mfa/setup — Provision Base32 TOTP secret and QR URI
    POST /auth/mfa/enable — Verify initial TOTP code and issue recovery codes
    POST /auth/mfa/verify — Validate 6-digit TOTP challenge
    POST /auth/mfa/recover — Redeem single-use recovery code
    POST /auth/mfa/disable — Disable MFA with password verification
"""


from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.core.exceptions import AuthenticationError
from app.services.auth_service import auth_service
from app.models.user import User
from app.schemas.auth import TokenResponse
from app.schemas.mfa import (
    MFADisableRequest,
    MFAEnableRequest,
    MFAEnableResponse,
    MFARecoveryRequest,
    MFASetupResponse,
    MFAVerifyRequest,
)
from app.services.mfa_service import mfa_service

router = APIRouter()


@router.post("/setup", response_model=MFASetupResponse)
async def setup_mfa(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MFASetupResponse:
    """Generate provisional TOTP secret and URI for mobile authenticator enrollment."""
    res = await mfa_service.setup_mfa(db, user_id=current_user.id)
    return MFASetupResponse(**res)


@router.post("/enable", response_model=MFAEnableResponse)
async def enable_mfa(
    data: MFAEnableRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MFAEnableResponse:
    """Verify first TOTP token, activate MFA on account, and return single-use recovery codes."""
    res = await mfa_service.enable_mfa(
        db,
        user_id=current_user.id,
        secret=data.secret,
        totp_code=data.totp_code,
    )
    await db.commit()
    return MFAEnableResponse(**res)


@router.post("/verify")
async def verify_totp(
    data: MFAVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    """Validate 6-digit TOTP code during authentication session."""
    valid = await mfa_service.verify_totp(db, user_id=current_user.id, totp_code=data.totp_code)
    if not valid:
        raise AuthenticationError("Invalid TOTP verification code")
    return {"verified": True}


@router.post("/recover", response_model=TokenResponse)
async def recover_mfa(
    data: MFARecoveryRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Redeem a single-use recovery code to bypass MFA and obtain session token."""
    # Look up user by email or username
    stmt = select(User).where(
        (User.email == data.user_identifier) | (User.username == data.user_identifier)
    )
    res = await db.execute(stmt)
    user = res.scalars().first()
    if not user:
        raise AuthenticationError("Invalid recovery credentials")

    try:
        token, _ = await auth_service.authenticate(
            db, username=user.username, password=data.password,
            second_factor=data.recovery_code, recovery_only=True,
        )
    except AuthenticationError:
        await db.commit()
        raise
    await db.commit()
    return TokenResponse(access_token=token, token_type="bearer")


@router.post("/disable")
async def disable_mfa(
    data: MFADisableRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Disable MFA after confirming user's current password."""
    await mfa_service.disable_mfa(db, user_id=current_user.id, password=data.password)
    await db.commit()
    return {"message": "MFA has been successfully disabled"}
