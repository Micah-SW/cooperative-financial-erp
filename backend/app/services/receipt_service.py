"""
Cryptographic Digital Receipt Engine.

Issues tamper-evident digital receipts with SHA-256 HMAC verification hashes
and structured QR-code payloads for cooperative contributions.
"""

import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.core.audit import log_audit_event
from app.core.exceptions import NotFoundException, ValidationError
from app.models.contribution import Contribution
from app.models import JournalEntry
from app.schemas.capability_expansion import DigitalReceiptResponse, ReceiptVerifyResponse


class ReceiptService:
    """Service for issuing and verifying cryptographic digital receipts."""

    async def _posted(self,db,contrib):
        if not contrib.journal_entry_id or not contrib.verified_by or not contrib.verified_at:
            return False
        return not await db.scalar(select(JournalEntry.id).where(JournalEntry.reversal_of_entry_id==contrib.journal_entry_id))

    def _compute_hash(
        self,
        receipt_number: str,
        member_number: str,
        total_amount: str,
        contrib_date: str,
        bank_ref: str,
        verified_by: str | None,
        verified_at: str | None,
    ) -> str:
        """Compute authoritative SHA-256 HMAC for the receipt."""
        key = settings.SECRET_KEY.encode("utf-8")
        payload = (
            f"{receipt_number}|{member_number}|{total_amount}|"
            f"{contrib_date}|{bank_ref}|{verified_by or 'SYSTEM'}|{verified_at or ''}"
        ).encode()
        return hashlib.sha256(key + payload).hexdigest()

    async def generate_digital_receipt(
        self, db: AsyncSession, contribution_id: uuid.UUID, user_id: uuid.UUID | None = None
    ) -> DigitalReceiptResponse:
        """Issue or retrieve cryptographic digital receipt for a verified contribution."""
        stmt = (
            select(Contribution)
            .options(selectinload(Contribution.member))
            .where(Contribution.id == contribution_id).with_for_update(of=Contribution).execution_options(populate_existing=True)
        )
        contrib = (await db.execute(stmt)).scalar_one_or_none()
        if not contrib:
            raise NotFoundException("Contribution record not found.")

        if contrib.status != "VERIFIED" or not await self._posted(db,contrib):
            raise ValidationError("Receipts require a verified and posted contribution without a reversal.")

        # Assign receipt number if not yet set
        if not contrib.receipt_number:
            date_prefix = contrib.contribution_date.strftime("%Y%m")
            contrib.receipt_number = f"REC-{date_prefix}-{contrib.id.hex.upper()}"

        # Calculate authoritative cryptographic hash
        r_hash = self._compute_hash(
            receipt_number=contrib.receipt_number,
            member_number=contrib.member.member_number,
            total_amount=f"{contrib.total_amount:.2f}",
            contrib_date=contrib.contribution_date.isoformat(),
            bank_ref=contrib.bank_reference,
            verified_by=str(contrib.verified_by) if contrib.verified_by else None,
            verified_at=contrib.verified_at.isoformat() if contrib.verified_at else None,
        )
        if contrib.receipt_hash and contrib.receipt_hash != r_hash:
            raise ValidationError("Receipt data differs from the original. Review before reissuing.")
        first_issue = not contrib.receipt_hash
        contrib.receipt_hash = r_hash

        # Build QR code payload
        vurl = f"/api/v1/receipts/verify/{contrib.receipt_number}"
        payload_dict = {
            "rec": contrib.receipt_number,
            "mem": contrib.member.member_number,
            "amt": f"{contrib.total_amount:.2f}",
            "dt": contrib.contribution_date.isoformat(),
            "ref": contrib.bank_reference,
            "hash": r_hash[:16],
            "vurl": vurl,
        }
        json_payload = json.dumps(payload_dict, separators=(",", ":"))
        contrib.receipt_payload = json_payload
        contrib.qr_payload = json_payload

        await db.flush()
        if first_issue and user_id:
            await log_audit_event(
                db,
                user_id=user_id,
                action="UPDATE",
                entity_type="ContributionReceipt",
                entity_id=contrib.id,
                new_values={"receipt_number": contrib.receipt_number, "receipt_hash": r_hash},
            )

        return DigitalReceiptResponse(
            receipt_number=contrib.receipt_number,
            contribution_id=contrib.id,
            member_id=contrib.member.id,
            member_number=contrib.member.member_number,
            member_name=contrib.member.full_name,
            total_amount=contrib.total_amount,
            equity_amount=contrib.member_amount,
            operating_amount=contrib.operating_amount,
            contribution_date=contrib.contribution_date,
            bank_reference=contrib.bank_reference,
            receipt_hash=r_hash,
            qr_payload=json_payload,
            verification_url=vurl,
        )

    async def verify_digital_receipt(
        self, db: AsyncSession, receipt_number: str
    ) -> ReceiptVerifyResponse:
        """Verify the authenticity and integrity of a digital receipt."""
        stmt = (
            select(Contribution)
            .options(selectinload(Contribution.member))
            .where(Contribution.receipt_number == receipt_number)
        )
        contrib = (await db.execute(stmt)).scalar_one_or_none()
        if not contrib:
            return ReceiptVerifyResponse(
                is_valid=False,
                receipt_number=receipt_number,
                status="NOT_FOUND",
            )

        recomputed = self._compute_hash(
            receipt_number=contrib.receipt_number,
            member_number=contrib.member.member_number,
            total_amount=f"{contrib.total_amount:.2f}",
            contrib_date=contrib.contribution_date.isoformat(),
            bank_ref=contrib.bank_reference,
            verified_by=str(contrib.verified_by) if contrib.verified_by else None,
            verified_at=contrib.verified_at.isoformat() if contrib.verified_at else None,
        )

        posted = await self._posted(db,contrib)
        is_valid = posted and recomputed == contrib.receipt_hash and contrib.status == "VERIFIED"

        return ReceiptVerifyResponse(
            is_valid=is_valid,
            receipt_number=contrib.receipt_number,
            member_number=contrib.member.member_number,
            member_name=contrib.member.full_name,
            amount=contrib.total_amount,
            contribution_date=contrib.contribution_date,
            bank_reference=contrib.bank_reference,
            verified_at=contrib.verified_at,
            status="VERIFIED" if is_valid else ("REVERSED" if contrib.status == "DISPUTED" or not posted else "TAMPERED"),
        )


receipt_service = ReceiptService()
