"""
System Configuration Service.

Module: Core
See: docs/archive/specifications/service-contracts.md → ConfigService
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit_service
from app.core.enums import AuditAction, ConfigValueType
from app.core.exceptions import BusinessValidationError, NotFoundError
from app.models.system_config import SystemConfig

MAX_MONETARY_VALUE = Decimal("999999999999.99")


def validate_config_value(
    value: str,
    value_type: str | ConfigValueType,
    key: str | None = None,
) -> str:
    """Validate that the string value conforms to the expected ConfigValueType and business rules."""
    vt = value_type.value if isinstance(value_type, ConfigValueType) else str(value_type)

    if vt == ConfigValueType.DECIMAL.value:
        try:
            d = Decimal(str(value).strip())
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise BusinessValidationError(f"Invalid decimal value: '{value}'") from exc
        if not d.is_finite():
            raise BusinessValidationError(f"Decimal value must be finite, got: '{value}'")
        if d.as_tuple().exponent < -2:
            raise BusinessValidationError(
                f"Decimal value '{value}' exceeds maximum allowed precision of 2 decimal places"
            )
        if abs(d) > MAX_MONETARY_VALUE:
            raise BusinessValidationError(
                f"Decimal value '{value}' exceeds maximum allowed precision of NUMERIC(15,2)"
            )
        if (
            key in {
                "SHARE_VALUE",
                "MEMBER_CONTRIBUTION_AMOUNT",
                "OPERATING_CONTRIBUTION_AMOUNT",
            }
            and d <= Decimal("0.00")
        ):
            raise BusinessValidationError(f"Configured {key} must be strictly positive, got: {d}")
    elif vt == ConfigValueType.INTEGER.value:
        try:
            i = int(str(value).strip())
        except (ValueError, TypeError) as exc:
            raise BusinessValidationError(f"Invalid integer value: '{value}'") from exc
        if key == "SHARES_PER_MEMBER" and i <= 0:
            raise BusinessValidationError(
                f"Configured SHARES_PER_MEMBER must be strictly positive, got: {i}"
            )
    elif vt == ConfigValueType.BOOLEAN.value:
        if str(value).strip().lower() not in ("true", "false", "1", "0"):
            raise BusinessValidationError(f"Invalid boolean value: '{value}'. Expected 'true' or 'false'")
    elif vt == ConfigValueType.STRING.value:
        if not str(value).strip():
            raise BusinessValidationError("String configuration value cannot be empty")
    else:
        raise BusinessValidationError(f"Unknown configuration value type: {vt}")

    return value


class ConfigService:
    """
    Manages effective-dated system configuration.

    Preserves full historical auditability.
    """

    async def get(
        self,
        db: AsyncSession,
        key: str,
        as_of: date | None = None,
    ) -> SystemConfig:
        """
        Get active configuration record or as-of a specific date.

        Guarantees:
        - When as_of is None, defaults to current date (date.today()).
        - Future-dated records (effective_from > current_date) are NOT returned as current.
        - Historical as_of queries return the unique record containing the specified date.

        Raises:
            NotFoundError: If key does not exist for the specified date.
        """
        query_date = as_of or date.today()
        stmt = (
            select(SystemConfig)
            .where(
                SystemConfig.config_key == key,
                SystemConfig.effective_from <= query_date,
                (SystemConfig.effective_to.is_(None) | (SystemConfig.effective_to >= query_date)),
            )
            .order_by(SystemConfig.effective_from.desc())
            .limit(1)
        )
        result = await db.execute(stmt)
        record = result.scalar_one_or_none()

        if not record:
            date_str = f" as of {query_date.isoformat()}"
            raise NotFoundError(f"Configuration key '{key}' not found{date_str}")

        return record

    async def get_current_config(
        self,
        db: AsyncSession,
        as_of: date | None = None,
    ) -> list[SystemConfig]:
        """Return all active configuration values valid as of the specified date (default today)."""
        query_date = as_of or date.today()
        stmt = (
            select(SystemConfig)
            .where(
                SystemConfig.effective_from <= query_date,
                (SystemConfig.effective_to.is_(None) | (SystemConfig.effective_to >= query_date)),
            )
            .order_by(SystemConfig.config_key.asc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_history(self, db: AsyncSession, key: str) -> list[SystemConfig]:
        """Return chronological history for a specific configuration key."""
        stmt = (
            select(SystemConfig)
            .where(SystemConfig.config_key == key)
            .order_by(SystemConfig.effective_from.desc())
        )
        result = await db.execute(stmt)
        records = list(result.scalars().all())
        if not records:
            raise NotFoundError(f"Configuration key '{key}' not found")
        return records

    async def update_config(
        self,
        db: AsyncSession,
        key: str,
        value: str,
        effective_from: date | None,
        user_id: uuid.UUID,
        description: str | None = None,
        ip_address: str | None = None,
    ) -> SystemConfig:
        """
        Update a configuration key using effective dating with row-level locking.

        Closes current active record (effective_to = effective_from - 1 day)
        and inserts a new active record.
        """
        eff_from = effective_from or date.today()

        # 1. Acquire row lock on the currently open record for this key (FOR UPDATE)
        stmt = (
            select(SystemConfig)
            .where(
                SystemConfig.config_key == key,
                SystemConfig.effective_to.is_(None),
            )
            .with_for_update()
        )
        result = await db.execute(stmt)
        current_record = result.scalar_one_or_none()

        if not current_record:
            # Fall back to locking the latest historical record if all are closed
            stmt_latest = (
                select(SystemConfig)
                .where(SystemConfig.config_key == key)
                .order_by(SystemConfig.effective_from.desc())
                .limit(1)
                .with_for_update()
            )
            result_latest = await db.execute(stmt_latest)
            current_record = result_latest.scalar_one_or_none()

        if not current_record:
            raise NotFoundError(f"Configuration key '{key}' not found")

        if eff_from <= current_record.effective_from:
            raise BusinessValidationError(
                f"New effective date ({eff_from}) must be strictly after current effective date ({current_record.effective_from})"
            )

        # 2. Validate value according to data type and business rules
        validate_config_value(value, current_record.value_type, key=key)

        # 3. Snapshot old_values BEFORE mutating current_record
        old_values = {
            "config_key": key,
            "config_value": current_record.config_value,
            "effective_from": (
                current_record.effective_from.isoformat()
                if current_record.effective_from
                else None
            ),
            "effective_to": (
                current_record.effective_to.isoformat()
                if current_record.effective_to
                else None
            ),
        }

        # 4. Close current record
        current_record.effective_to = eff_from - timedelta(days=1)

        # 5. Insert new record
        new_record = SystemConfig(
            id=uuid.uuid4(),
            config_key=key,
            config_value=value,
            value_type=current_record.value_type,
            description=description or current_record.description,
            effective_from=eff_from,
            effective_to=None,
            created_by=user_id,
        )
        db.add(new_record)
        await db.flush()

        # 6. Audit event
        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.CONFIG_CHANGE,
            entity_type="SystemConfig",
            entity_id=new_record.id,
            old_values=old_values,
            new_values={
                "config_key": key,
                "config_value": new_record.config_value,
                "effective_from": new_record.effective_from.isoformat(),
                "effective_to": None,
            },
            ip_address=ip_address,
        )

        return new_record


config_service = ConfigService()
