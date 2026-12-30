"""
Authentication Pydantic Schemas.

Module: Core
See: docs/archive/specifications/api-contract.md → Authentication
"""


from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.core.enums import UserRole
from app.schemas.user import UserResponse


class LoginRequest(BaseModel):
    """User credentials for login."""

    username: str = Field(min_length=1, description="Username")
    second_factor: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=1, description="Plain text password")


class LoginResponse(BaseModel):
    """Authentication token response."""

    access_token: str = Field(description="JWT access token")
    token_type: str = Field(default="bearer", description="Token type")
    expires_in: int = Field(description="Token expiration duration in seconds")
    user: UserResponse = Field(description="Authenticated user details")


class TokenResponse(BaseModel):
    """Generic token response."""

    access_token: str = Field(description="JWT access token")
    token_type: str = Field(default="bearer", description="Token type")


class TokenPayload(BaseModel):
    """Claims contained within a decoded JWT."""

    sub: str = Field(description="User UUID as subject")
    username: str = Field(description="Username")
    role: UserRole = Field(description="User role")
    issued_us: int
    exp: int = Field(description="Expiration timestamp")


class ChangePasswordRequest(BaseModel):
    """Payload to update password."""

    current_password: str = Field(min_length=1, description="Current password")
    new_password: str = Field(min_length=8, description="New password")

    @model_validator(mode="before")
    @classmethod
    def handle_old_password(cls, data: Any) -> Any:
        if isinstance(data, dict) and "old_password" in data and "current_password" not in data:
            data["current_password"] = data["old_password"]
        return data


class MessageResponse(BaseModel):
    """Generic message response."""

    message: str
