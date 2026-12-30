"""
Multi-Factor Authentication (MFA) Pydantic Schemas.
"""

from pydantic import BaseModel


class MFASetupResponse(BaseModel):
    secret: str
    otpauth_uri: str


class MFAEnableRequest(BaseModel):
    secret: str
    totp_code: str


class MFAEnableResponse(BaseModel):
    is_mfa_enabled: bool
    recovery_codes: list[str]
    message: str


class MFAVerifyRequest(BaseModel):
    totp_code: str


class MFARecoveryRequest(BaseModel):
    password: str
    user_identifier: str
    recovery_code: str


class MFADisableRequest(BaseModel):
    password: str
