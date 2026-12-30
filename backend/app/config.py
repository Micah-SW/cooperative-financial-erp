"""
Application Configuration via Environment Variables.

Responsibility:
    - Load all configuration from environment variables / .env file
    - Provide typed, validated settings to the application
    - Single source for all environment-driven configuration

Dependencies:
    - pydantic-settings (BaseSettings)

Must NOT:
    - Contain business logic
    - Contain business-rule configuration (those go in system_config table)
    - Hard-code sensitive values
"""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment or .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENVIRONMENT: str = Field(
        default="development",
        description="Runtime environment: development, staging, production, test",
    )
    APP_VERSION: str = Field(
        default="0.1.0",
        description="Application semantic version",
    )
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://coop_user:coop_password@localhost:5432/coop_erp",
        description="Async database connection string",
    )
    SECRET_KEY: str = Field(
        default="change-me-to-a-real-secret-key",
        description="Secret key for JWT generation/validation",
    )
    MFA_KEYS: str = Field(default="", repr=False, description="Comma-separated Fernet keys, newest first")
    JWT_ALGORITHM: str = Field(default="HS256", description="JWT signing algorithm")
    JWT_EXPIRATION_MINUTES: int = Field(
        default=480, description="Access token expiration in minutes"
    )
    APP_NAME: str = Field(
        default="Cooperative Financial Management ERP",
        description="Application name",
    )
    DEBUG: bool = Field(default=False, description="Debug mode flag")
    CORS_ORIGINS: list[str] = Field(
        default=["http://localhost:3000"],
        description="Allowed CORS origins",
    )

    def validate_production_settings(self) -> None:
        """Validate that production environment does not use insecure default configurations."""
        env = self.ENVIRONMENT.strip().lower()
        if env in ("production", "prod"):
            known_insecure_keys = {
                "change-me-to-a-real-secret-key",
                "change-me-in-production",
                "secret",
                "dev-secret-key",
                "default-secret-key",
            }
            known_insecure_prefixes = (
                "change-me",
                "dev-secret",
                "default-secret",
            )
            secret_key_clean = self.SECRET_KEY.strip()
            secret_key_lower = secret_key_clean.lower()

            if (
                len(secret_key_clean) < 32
                or secret_key_lower in known_insecure_keys
                or any(secret_key_lower.startswith(prefix) for prefix in known_insecure_prefixes)
            ):
                raise ValueError(
                    "CRITICAL SECURITY CONFIGURATION ERROR: SECRET_KEY must be a cryptographically "
                    "secure string of at least 32 characters in production."
                )

            insecure_db_patterns = (
                "coop_password",
                "localhost",
                "127.0.0.1",
                "postgres:postgres",
            )
            db_url_lower = self.DATABASE_URL.lower()
            if any(pattern in db_url_lower for pattern in insecure_db_patterns):
                raise ValueError(
                    "CRITICAL SECURITY CONFIGURATION ERROR: Default development credentials "
                    "or localhost detected in DATABASE_URL for production."
                )

            if self.DEBUG:
                raise ValueError(
                    "CRITICAL SECURITY CONFIGURATION ERROR: DEBUG mode cannot be enabled in production."
                )


settings = Settings()
