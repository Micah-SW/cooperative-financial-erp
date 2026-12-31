"""
Member Self-Service Portal Service.

Provides authenticated member digital profile, KYC management,
and cryptographic digital passbook backed by immutable ledger entries.
"""

import hashlib
import hmac
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.core.audit import log_audit_event
from app.core.exceptions import NotFoundException, ValidationError
from app.models.contribution import Contribution
from app.models.ledger import Account, JournalEntry, JournalLine
from app.models.member import Member
from app.models.member_kyc import MemberKYC
from app.models.user import User
from app.schemas.capability_expansion import (
    KYCResponse,
    KYCSubmitRequest,
    MemberPassbookResponse,
    MemberPortalProfileResponse,
    PassbookEntryResponse,
)


class PortalService:
    """Service providing member self-service portal functionality."""

    async def get_user_member(self, db: AsyncSession, user_id: uuid.UUID) -> Member:
        """Resolve the Member entity bound to a user account."""
        user_stmt = select(User).options(selectinload(User.member)).where(User.id == user_id)
        user = (await db.execute(user_stmt)).scalar_one_or_none()
        if not user:
            raise NotFoundException("User account not found.")

        if user.member_id:
            member_stmt = (
                select(Member)
                .options(selectinload(Member.kyc), selectinload(Member.shares))
                .where(Member.id == user.member_id)
                .execution_options(populate_existing=True)
            )
            member = (await db.execute(member_stmt)).scalar_one_or_none()
            if member:
                return member

        raise NotFoundException("No cooperative member profile linked to this user account.")

    async def get_member_profile(
        self, db: AsyncSession, user_id: uuid.UUID
    ) -> MemberPortalProfileResponse:
        """Retrieve the logged-in member's complete profile and balance summary."""
        member = await self.get_user_member(db, user_id)

        # Total contributions verified
        contrib_stmt = select(func.coalesce(func.sum(Contribution.total_amount), Decimal("0.00"))).where(
            Contribution.member_id == member.id,
            Contribution.status == "VERIFIED",
        )
        total_contributions = (await db.execute(contrib_stmt)).scalar_one()

        # Current ledger balance on Account 2010 (Member Refundable Control: credits - debits)
        bal_stmt = (
            select(
                func.coalesce(
                    func.sum(JournalLine.credit_amount - JournalLine.debit_amount),
                    Decimal("0.00"),
                )
            )
            .join(Account, JournalLine.account_id == Account.id)
            .join(JournalEntry, JournalLine.journal_entry_id == JournalEntry.id)
            .where(
                JournalLine.member_id == member.id,
                Account.code == "2010",
            )
        )
        current_balance = (await db.execute(bal_stmt)).scalar_one()

        kyc_data = KYCResponse.model_validate(member.kyc) if member.kyc else None

        if kyc_data and kyc_data.verification_status == 'VERIFIED' and kyc_data.id_expiry_date:
            from app.services.controls import today, rules
            days = (kyc_data.id_expiry_date - today()).days
            if days < 0:
                kyc_data.renewal_status = "Expired"
            elif days <= (await rules(db)).renewal_notice_days:
                kyc_data.renewal_status = "Renewal due"

        return MemberPortalProfileResponse(
            member_id=member.id,
            member_number=member.member_number,
            full_name=member.full_name,
            phone=member.phone,
            email=member.email,
            date_joined=member.date_joined,
            status=member.status.value if hasattr(member.status, "value") else str(member.status),
            share_count=member.current_share_count,
            total_share_value=member.current_share_value,
            total_contributions=total_contributions,
            current_balance=current_balance,
            kyc=kyc_data,
        )

    async def submit_or_update_kyc(
        self, db: AsyncSession, user_id: uuid.UUID, kyc_in: KYCSubmitRequest
    ) -> MemberKYC:
        """Submit or update member KYC details."""
        member = await self.get_user_member(db, user_id)

        from app.services.controls import today
        await db.scalar(select(Member.id).where(Member.id == member.id).with_for_update())
        stmt = select(MemberKYC).where(MemberKYC.member_id == member.id).with_for_update().execution_options(populate_existing=True)
        kyc = (await db.execute(stmt)).scalar_one_or_none()

        if kyc:
            for field in ("id_issue_date", "id_expiry_date", "id_document_url"):
                if field not in kyc_in.model_fields_set:
                    setattr(kyc_in, field, getattr(kyc,field))
            if kyc.id_expiry_date and not kyc_in.id_expiry_date and (
                kyc.id_number == kyc_in.id_number and kyc.id_type == kyc_in.id_type
            ):
                raise ValidationError("Supply an expiry date for the existing document.")
        issued, expiry = kyc_in.id_issue_date, kyc_in.id_expiry_date
        if issued and (issued > today() or (expiry and issued > expiry)):
            raise ValidationError("Check the document issue and expiry dates.")
        if expiry and expiry < today():
            raise ValidationError("Please provide a current identity document.")
        now = datetime.now(UTC)
        if kyc:
            kyc.id_type = kyc_in.id_type
            kyc.id_number = kyc_in.id_number
            kyc.id_issue_date = kyc_in.id_issue_date
            kyc.id_expiry_date = kyc_in.id_expiry_date
            kyc.id_document_url = kyc_in.id_document_url
            kyc.emergency_contact_name = kyc_in.emergency_contact_name
            kyc.emergency_contact_phone = kyc_in.emergency_contact_phone
            kyc.emergency_contact_relationship = kyc_in.emergency_contact_relationship
            kyc.payout_bank_name = kyc_in.payout_bank_name
            kyc.payout_account_number = kyc_in.payout_account_number
            kyc.payout_account_holder = kyc_in.payout_account_holder
            kyc.verification_status = "PENDING"
            kyc.verified_at = kyc.verified_by = kyc.verification_notes = None
            kyc.updated_at = now
        else:
            kyc = MemberKYC(
                id=uuid.uuid4(),
                member_id=member.id,
                id_type=kyc_in.id_type,
                id_number=kyc_in.id_number,
                id_issue_date=kyc_in.id_issue_date,
                id_expiry_date=kyc_in.id_expiry_date,
                id_document_url=kyc_in.id_document_url,
                emergency_contact_name=kyc_in.emergency_contact_name,
                emergency_contact_phone=kyc_in.emergency_contact_phone,
                emergency_contact_relationship=kyc_in.emergency_contact_relationship,
                payout_bank_name=kyc_in.payout_bank_name,
                payout_account_number=kyc_in.payout_account_number,
                payout_account_holder=kyc_in.payout_account_holder,
                verification_status="PENDING",
                created_at=now,
            )
            db.add(kyc)

        await db.flush()
        await log_audit_event(
            db,
            user_id=user_id,
            action="UPDATE",
            entity_type="MemberKYC",
            entity_id=kyc.id,
            new_values={"verification_status": "PENDING", "id_type": kyc.id_type},
        )
        return kyc

    async def verify_kyc(
        self,
        db: AsyncSession,
        member_id: uuid.UUID,
        verifier_id: uuid.UUID,
        status: str,
        notes: str | None = None,
        revision: str | None = None,
    ) -> MemberKYC:
        """Administrative verification or rejection of member KYC."""
        if status not in ("VERIFIED", "REJECTED"):
            raise ValidationError("Status must be either VERIFIED or REJECTED.")

        stmt = select(MemberKYC).where(MemberKYC.member_id == member_id).with_for_update().execution_options(populate_existing=True)
        kyc = (await db.execute(stmt)).scalar_one_or_none()
        if not kyc:
            raise NotFoundException("Member KYC record not found.")

        from app.services.controls import today
        verifier = await db.get(User,verifier_id)
        if verifier.member_id == member_id:
            raise ValidationError("A different person must review this identity.")
        if kyc.verification_status!="PENDING" or (revision and revision!=(kyc.updated_at or kyc.created_at).isoformat()):
            raise ValidationError("Submission changed or already reviewed. Reload the queue.")
        from app.services.controls import rules
        from app.models import DocumentVault
        if status=="VERIFIED" and (await rules(db)).identity_evidence and not await db.scalar(select(DocumentVault.id).where(DocumentVault.entity_type=="MEMBER_KYC", DocumentVault.entity_id==member_id).limit(1)):
            from app.core.exceptions import BusinessValidationError
            raise BusinessValidationError("Upload identity evidence to the member vault before verification.")
        if status=="VERIFIED" and kyc.id_expiry_date and kyc.id_expiry_date<today():
            raise ValidationError("Request a current document before verification.")
        now = datetime.now(UTC)
        kyc.verification_status = status
        kyc.verified_by = verifier_id
        kyc.verified_at = now
        kyc.verification_notes = notes
        kyc.updated_at = now

        await db.flush()
        await log_audit_event(
            db,
            user_id=verifier_id,
            action="VERIFY",
            entity_type="MemberKYC",
            entity_id=kyc.id,
            new_values={"verification_status": status, "verified_at": now.isoformat()},
        )
        return kyc

    async def get_digital_passbook(
        self, db: AsyncSession, user_id: uuid.UUID, limit: int = 100, offset: int = 0
    ) -> MemberPassbookResponse:
        """
        Generate digital passbook lines from immutable posted journal entries.
        Includes running balance and tamper-evident SHA-256 HMAC verification seals.
        """
        member = await self.get_user_member(db, user_id)

        # Retrieve all posted lines affecting member equity/refundable control
        lines_stmt = (
            select(
                JournalLine.id,
                JournalLine.debit_amount,
                JournalLine.credit_amount,
                JournalLine.description,
                Account.code.label("account_code"),
                JournalEntry.id.label("journal_entry_id"),
                JournalEntry.entry_date,
                JournalEntry.posted_at,
            )
            .join(Account, JournalLine.account_id == Account.id)
            .join(JournalEntry, JournalLine.journal_entry_id == JournalEntry.id)
            .where(
                JournalLine.member_id == member.id,
                Account.code.in_(["2010", "3010"]),
            )
            .order_by(JournalEntry.entry_date.asc(), JournalEntry.posted_at.asc(), JournalLine.line_no.asc())
        )
        rows = (await db.execute(lines_stmt)).all()

        secret_key = settings.SECRET_KEY.encode("utf-8")
        running_bal = Decimal("0.00")
        all_entries: list[PassbookEntryResponse] = []

        for idx, row in enumerate(rows, start=1):
            dep = row.credit_amount
            wd = row.debit_amount
            running_bal += dep - wd

            seal_raw = f"{idx}|{row.entry_date}|{row.journal_entry_id}|{dep}|{wd}|{running_bal}".encode()
            seal = hmac.new(secret_key, seal_raw, hashlib.sha256).hexdigest()[:16]

            all_entries.append(
                PassbookEntryResponse(
                    entry_number=idx,
                    entry_date=row.entry_date,
                    reference=f"JE-{str(row.journal_entry_id)[:8].upper()}",
                    description=row.description or "General Ledger Posting",
                    account_code=row.account_code,
                    deposit_amount=dep,
                    withdrawal_amount=wd,
                    running_balance=running_bal,
                    verification_seal=seal,
                )
            )

        total_count = len(all_entries)
        paginated = all_entries[offset : offset + limit]

        return MemberPassbookResponse(
            member_id=member.id,
            member_number=member.member_number,
            full_name=member.full_name,
            total_entries=total_count,
            current_balance=running_bal,
            entries=paginated,
        )


portal_service = PortalService()
