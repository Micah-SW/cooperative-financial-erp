"""
Stakeholder & 2-Person Break-Glass Recovery Service.

Standards:
    - 2-of-3 Cooperative Trustee Authorization Quorum
    - Zero backdoor / zero universal master key guarantee
    - Ephemeral single-use recovery token (15-minute validity)
    - Full cryptographic audit trail logging per NIST SP 800-92 / OWASP ASVS
"""

import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.audit import audit_service
from app.core.enums import AuditAction, BreakGlassStatus
from app.core.exceptions import AuthenticationError, BusinessValidationError, NotFoundError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.break_glass import BreakGlassApproval, BreakGlassIncident, Trustee
from app.models.user import User

logger = logging.getLogger("coop_break_glass")
def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class BreakGlassService:
    """Cooperative trustee emergency recovery coordinator enforcing 2-person sign-off."""

    async def initiate_incident(
        self,
        db: AsyncSession,
        *,
        target_user_identifier: str,
        initiator_name: str,
        initiator_email: str,
        reason: str,
        client_ip: str | None = None,
    ) -> BreakGlassIncident:
        """
        Initiate an emergency recovery incident with 15-minute challenge window.
        """
        # Look up target user by ID or email
        user_stmt = select(User).where(
            (User.email == target_user_identifier)
            | (User.username == target_user_identifier)
        )
        try:
            user_uuid = uuid.UUID(target_user_identifier)
            user_stmt = select(User).where(
                (User.id == user_uuid)
                | (User.email == target_user_identifier)
                | (User.username == target_user_identifier)
            )
        except (ValueError, TypeError):
            pass

        res = await db.execute(user_stmt)
        target_user = res.scalars().first()
        if not target_user:
            raise NotFoundError(f"Target user '{target_user_identifier}' not found")

        now_utc = datetime.now(UTC)
        incident_number = f"BG-{now_utc.strftime('%Y%m%d')}-{secrets.token_hex(4).upper()}"
        challenge_nonce = secrets.token_hex(32)
        expires_at = now_utc + timedelta(minutes=15)

        incident = BreakGlassIncident(
            incident_number=incident_number,
            target_user_id=target_user.id,
            initiator_name=initiator_name,
            initiator_email=initiator_email,
            reason=reason,
            challenge_nonce=challenge_nonce,
            status=BreakGlassStatus.PENDING.value,
            approvals_required=2,
            expires_at=expires_at,
            created_by_ip=client_ip,
            created_at=now_utc,
        )
        db.add(incident)
        await db.flush()

        await audit_service.log(
            db,
            user_id=target_user.id,
            action=AuditAction.BREAK_GLASS,
            entity_type="BreakGlassIncident",
            entity_id=incident.id,
            new_values={
                "incident_number": incident_number,
                "reason": reason,
                "initiator_email": initiator_email,
                "status": "PENDING",
            },
            ip_address=client_ip,
            business_justification=f"Emergency Break-Glass initiated: {reason}",
        )

        return incident

    async def approve_incident(
        self,
        db: AsyncSession,
        *,
        incident_identifier: str | uuid.UUID,
        trustee_identifier: str | uuid.UUID,
        passphrase: str,
        ip_address: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """
        Record a trustee approval. If 2 distinct trustee approvals are met, issues emergency recovery token.
        """
        # Look up incident
        if isinstance(incident_identifier, uuid.UUID):
            inc_stmt = select(BreakGlassIncident).where(BreakGlassIncident.id == incident_identifier)
        else:
            inc_stmt = select(BreakGlassIncident).where(
                (BreakGlassIncident.incident_number == incident_identifier)
                | (BreakGlassIncident.id == uuid.UUID(incident_identifier) if self._is_uuid(incident_identifier) else False)
            )
        inc_res = await db.execute(inc_stmt)
        incident = inc_res.scalars().first()
        if not incident:
            raise NotFoundError("Break-glass incident not found")

        now_utc = datetime.now(UTC)
        if incident.status != BreakGlassStatus.PENDING.value:
            raise BusinessValidationError(
                f"Incident is not in PENDING status (current status: {incident.status})"
            )

        if _ensure_utc(incident.expires_at) < now_utc:
            incident.status = BreakGlassStatus.EXPIRED.value
            await db.flush()
            raise BusinessValidationError("Break-glass incident has expired. A new incident must be initiated.")

        # Look up trustee
        if isinstance(trustee_identifier, uuid.UUID):
            tr_stmt = select(Trustee).where(Trustee.id == trustee_identifier)
        else:
            tr_stmt = select(Trustee).where(
                (Trustee.email == trustee_identifier)
                | (Trustee.id == uuid.UUID(trustee_identifier) if self._is_uuid(trustee_identifier) else False)
            )
        tr_res = await db.execute(tr_stmt)
        trustee = tr_res.scalars().first()
        if not trustee:
            raise NotFoundError("Trustee not found")

        if not trustee.is_active:
            raise BusinessValidationError(f"Trustee '{trustee.full_name}' is inactive and cannot authorize emergency recovery.")

        # Verify trustee credentials/passphrase
        if not verify_password(passphrase, trustee.public_key_or_token_hash):
            raise AuthenticationError("Trustee passphrase verification failed.")

        # Check for duplicate approval by the same trustee
        dup_stmt = select(BreakGlassApproval).where(
            BreakGlassApproval.incident_id == incident.id,
            BreakGlassApproval.trustee_id == trustee.id,
        )
        dup_res = await db.execute(dup_stmt)
        if dup_res.scalars().first():
            raise BusinessValidationError("Trustee has already approved this incident. Distinct 2-person sign-off is required.")

        # Record approval
        approval_sig = secrets.token_hex(32)
        approval = BreakGlassApproval(
            incident_id=incident.id,
            trustee_id=trustee.id,
            signature=approval_sig,
            approved_at=now_utc,
            ip_address=ip_address,
            notes=notes,
        )
        db.add(approval)
        await db.flush()

        # Count total approvals for this incident
        all_appr_stmt = select(BreakGlassApproval).where(BreakGlassApproval.incident_id == incident.id)
        all_appr_res = await db.execute(all_appr_stmt)
        all_approvals = list(all_appr_res.scalars().all())

        emergency_token: str | None = None
        if len(all_approvals) >= incident.approvals_required:
            incident.status = BreakGlassStatus.APPROVED.value
            incident.approved_at = now_utc

            # Generate short-lived emergency administrative recovery token (15m validity)
            token_payload = {
                "sub": str(incident.target_user_id),
                "incident_id": str(incident.id),
                "incident_number": incident.incident_number,
                "break_glass": True,
                "role": "ADMIN",
            }
            emergency_token = create_access_token(token_payload, expires_delta=timedelta(minutes=15))

            await audit_service.log(
                db,
                user_id=incident.target_user_id,
                action=AuditAction.BREAK_GLASS,
                entity_type="BreakGlassIncident",
                entity_id=incident.id,
                new_values={
                    "status": "APPROVED",
                    "approving_trustees": [str(a.trustee_id) for a in all_approvals],
                },
                ip_address=ip_address,
                business_justification="Break-glass 2-person trustee authorization threshold satisfied. Emergency recovery token issued.",
            )

        return {
            "incident_number": incident.incident_number,
            "status": incident.status,
            "approvals_recorded": len(all_approvals),
            "approvals_required": incident.approvals_required,
            "is_quorum_met": incident.status == BreakGlassStatus.APPROVED.value,
            "emergency_token": emergency_token,
            "message": (
                "2-of-3 Trustee quorum reached! Temporary emergency recovery token issued (15m expiration)."
                if emergency_token
                else f"Trustee approval recorded ({len(all_approvals)}/{incident.approvals_required}). Awaiting second trustee."
            ),
        }

    async def execute_recovery(
        self,
        db: AsyncSession,
        *,
        incident_identifier: str | uuid.UUID,
        emergency_token: str,
        new_password: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """
        Execute emergency recovery: validates the ephemeral emergency token, resets target user password,
        clears lockouts and existing MFA, and marks incident EXECUTED.
        """
        # Validate emergency token
        try:
            payload = jwt.decode(
                emergency_token,
                settings.SECRET_KEY,
                algorithms=[settings.JWT_ALGORITHM],
            )
            if not payload.get("break_glass"):
                raise AuthenticationError("Invalid recovery token: missing break_glass claim")
            target_user_id = uuid.UUID(payload.get("sub"))
            token_incident_id = uuid.UUID(payload.get("incident_id"))
        except (JWTError, ValueError, TypeError) as err:
            raise AuthenticationError(f"Emergency token validation failed: {err}") from err

        # Look up incident
        inc_stmt = select(BreakGlassIncident).where(BreakGlassIncident.id == token_incident_id)
        inc_res = await db.execute(inc_stmt)
        incident = inc_res.scalars().first()
        if not incident:
            raise NotFoundError("Break-glass incident not found")

        # Validate that incident matches incident_identifier parameter
        if isinstance(incident_identifier, uuid.UUID):
            if incident.id != incident_identifier:
                raise BusinessValidationError("Emergency token incident ID does not match specified incident ID")
        else:
            if str(incident.id) != str(incident_identifier) and incident.incident_number != str(incident_identifier):
                raise BusinessValidationError("Emergency token incident ID does not match specified incident identifier")

        now_utc = datetime.now(UTC)
        if incident.status != BreakGlassStatus.APPROVED.value:
            raise BusinessValidationError(f"Incident is not in APPROVED state (current status: {incident.status})")

        if _ensure_utc(incident.expires_at) < now_utc:
            incident.status = BreakGlassStatus.EXPIRED.value
            await db.flush()
            raise BusinessValidationError("Emergency recovery window has expired.")

        # Look up target user
        user_stmt = select(User).where(User.id == target_user_id)
        user_res = await db.execute(user_stmt)
        target_user = user_res.scalars().first()
        if not target_user:
            raise NotFoundError("Target user not found")

        # Update password and security attributes
        target_user.hashed_password = hash_password(new_password)
        target_user.password_changed_at = now_utc
        target_user.failed_login_attempts = 0
        target_user.locked_until = None
        # Force re-enrollment of MFA
        target_user.is_mfa_enabled = False
        target_user.totp_secret = None
        target_user.mfa_enrolled_at = None

        # Mark incident EXECUTED
        incident.status = BreakGlassStatus.EXECUTED.value
        incident.executed_at = now_utc

        await audit_service.log(
            db,
            user_id=target_user.id,
            action=AuditAction.RECOVERY,
            entity_type="User",
            entity_id=target_user.id,
            new_values={
                "password_rotated": True,
                "incident_number": incident.incident_number,
                "mfa_reset": True,
            },
            ip_address=ip_address,
            business_justification="Emergency break-glass recovery executed. User password rotated and MFA reset for re-enrollment.",
        )

        return {
            "success": True,
            "incident_number": incident.incident_number,
            "user_id": str(target_user.id),
            "message": "Password successfully reset via 2-person break-glass procedure. Sign in and enroll new MFA authenticator.",
        }

    async def list_incidents(
        self,
        db: AsyncSession,
        status_filter: str | None = None,
    ) -> list[BreakGlassIncident]:
        """List break-glass incidents with optional status filter."""
        stmt = select(BreakGlassIncident).order_by(BreakGlassIncident.created_at.desc())
        if status_filter:
            stmt = stmt.where(BreakGlassIncident.status == status_filter)
        res = await db.execute(stmt)
        return list(res.scalars().all())

    async def list_trustees(self, db: AsyncSession) -> list[Trustee]:
        """List active designated cooperative trustees."""
        stmt = select(Trustee).where(Trustee.is_active == True).order_by(Trustee.created_at.asc())
        res = await db.execute(stmt)
        return list(res.scalars().all())

    @staticmethod
    def _is_uuid(val: str) -> bool:
        try:
            uuid.UUID(str(val))
            return True
        except (ValueError, TypeError):
            return False


break_glass_service = BreakGlassService()
