import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, ContributionStatus, JournalEntryType, MemberStatus
from app.core.exceptions import (
    BusinessValidationError,
    DuplicateError,
    InvalidStateTransitionError,
    NotFoundError,
)
from app.core.pagination import PaginatedResult, paginate
from app.models.contribution import Contribution
from app.models.fund import Fund
from app.models.member import Member
from app.schemas.contribution import ContributionCreate
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.audit_service import audit_service
from app.services.ledger_service import ledger_service


async def _allocation_funds(db: AsyncSession):
    query = select(Fund).where(Fund.fund_type.in_(["MEMBER_EQUITY", "OPERATING"]),
                               Fund.is_active.is_(True)).order_by(Fund.id).with_for_update()
    rows = list(await db.scalars(query.execution_options(populate_existing=True)))
    if len({row.fund_type for row in rows}) != len(rows):
        raise BusinessValidationError("Resolve duplicate active contribution funds before posting.")
    return rows


class ContributionService:
    """Handles contribution recording, deposit verification, and reversal workflows."""

    async def list_contributions(
        self,
        db: AsyncSession,
        *,
        member_id: uuid.UUID | None = None,
        status: ContributionStatus | None = None,
        period: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        page: int = 1,
        per_page: int = 25,
    ) -> PaginatedResult:
        query = select(Contribution).order_by(Contribution.contribution_date.desc(), Contribution.created_at.desc())
        if member_id:
            query = query.where(Contribution.member_id == member_id)
        if status:
            query = query.where(Contribution.status == status.value if hasattr(status, "value") else str(status))
        if period:
            query = query.where(Contribution.period_label == period)
        if from_date:
            query = query.where(Contribution.contribution_date >= from_date)
        if to_date:
            query = query.where(Contribution.contribution_date <= to_date)

        return await paginate(db, query, page=page, per_page=per_page)

    async def get_contribution(self, db: AsyncSession, contribution_id: uuid.UUID) -> Contribution:
        stmt = select(Contribution).where(Contribution.id == contribution_id)
        contrib = (await db.execute(stmt)).scalar_one_or_none()
        if not contrib:
            raise NotFoundError(f"Contribution '{contribution_id}' not found.")
        return contrib

    async def record_contribution(
        self,
        db: AsyncSession,
        data: ContributionCreate,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> Contribution:
        from app.services.controls import check_open
        await check_open(db,data.contribution_date)
        # 1. Member existence & active status check
        stmt = select(Member).where(Member.id == data.member_id)
        member = (await db.execute(stmt)).scalar_one_or_none()
        if not member:
            raise NotFoundError(f"Member '{data.member_id}' not found.")
        if member.status != MemberStatus.ACTIVE.value and member.status != MemberStatus.ACTIVE:
            raise BusinessValidationError(
                f"Cannot record contribution: member status is '{member.status}'."
            )

        # 2. Duplicate bank reference check
        stmt_dup = select(Contribution).where(Contribution.bank_reference == data.bank_reference)
        existing = (await db.execute(stmt_dup)).scalar_one_or_none()
        if existing:
            raise DuplicateError(f"Contribution with bank reference '{data.bank_reference}' already exists.")

        # 3. Create contribution in RECORDED status
        total = data.member_amount + data.operating_amount
        contribution = Contribution(
            id=uuid.uuid4(),
            member_id=data.member_id,
            contribution_date=data.contribution_date,
            member_amount=data.member_amount,
            operating_amount=data.operating_amount,
            total_amount=total,
            bank_reference=data.bank_reference,
            period_label=data.period_label,
            status=ContributionStatus.RECORDED.value,
            notes=data.notes,
            created_by=user_id,
        )
        db.add(contribution)
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="Contribution",
            entity_id=contribution.id,
            ip_address=ip_address,
            new_values={
                "member_number": member.member_number,
                "total_amount": str(total),
                "bank_ref": data.bank_reference,
            },
        )
        return contribution

    async def verify_contribution(
        self,
        db: AsyncSession,
        contribution_id: uuid.UUID,
        user_id: uuid.UUID,
        notes: str | None = None,
        ip_address: str | None = None,
    ) -> Contribution:
        stmt = select(Contribution).where(Contribution.id == contribution_id).with_for_update()
        contrib = (await db.execute(stmt)).scalar_one_or_none()
        if not contrib:
            raise NotFoundError(f"Contribution '{contribution_id}' not found.")
        if contrib.status == ContributionStatus.VERIFIED.value or contrib.status == ContributionStatus.VERIFIED:
            return contrib
        if contrib.status != ContributionStatus.RECORDED.value and contrib.status != ContributionStatus.RECORDED:
            raise InvalidStateTransitionError("Contribution", contrib.status, "VERIFIED")

        from app.services.controls import rules
        if contrib.created_by == user_id and (await rules(db)).strict:
            raise BusinessValidationError("A different officer must verify this contribution.")
        funds = await _allocation_funds(db)
        # Automatic double-entry posting:
        # Dr 1010 Bank / Cash Control (total)
        # Cr 2010 Member Refundable Control (member_amount, tagged with member_id)
        # Cr 4010 Operating Contribution Income (operating_amount)
        lines = [JournalLineInput(account_code="1010", bank_account_id=contrib.bank_account_id, debit=contrib.total_amount,
                                  credit=Decimal("0.00"), description="Bank deposit")]
        if contrib.member_amount:
            lines.append(JournalLineInput(account_code="2010", debit=Decimal("0.00"), credit=contrib.member_amount,
                                         member_id=contrib.member_id, description="Member refundable capital"))
        if contrib.operating_amount:
            lines.append(JournalLineInput(account_code="4010", debit=Decimal("0.00"), credit=contrib.operating_amount,
                                         description="Operating contribution"))
        post_payload = JournalEntryCreate(
            entry_date=contrib.contribution_date,
            reference_type="CONTRIBUTION",
            reference_id=contrib.id,
            entry_type=JournalEntryType.CONTRIBUTION.value,
            description=f"Monthly contribution deposit: Ref {contrib.bank_reference} ({contrib.period_label or ''})",
            idempotency_key=f"contrib-verify-{contrib.id}",
            lines=lines,
        )
        entry = await ledger_service.post_journal_entry(
            db, data=post_payload, user_id=user_id, ip_address=ip_address
        )

        contrib.status = ContributionStatus.VERIFIED.value
        contrib.verified_by = user_id
        contrib.verified_at = datetime.now(UTC)
        contrib.verification_notes = notes
        contrib.journal_entry_id = entry.id

        await db.flush()
        from app.services.receipt_service import receipt_service
        await receipt_service.generate_digital_receipt(db, contrib.id, user_id)
        # Update fund balances if funds exist
        for fund in funds:
            if fund.fund_type == "MEMBER_EQUITY":
                fund.current_balance += contrib.member_amount
            elif fund.fund_type == "OPERATING":
                fund.current_balance += contrib.operating_amount

        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.VERIFY,
            entity_type="Contribution",
            entity_id=contrib.id,
            ip_address=ip_address,
            new_values={
                "journal_entry_id": str(entry.id),
                "verified_at": contrib.verified_at.isoformat() if contrib.verified_at else None,
            },
        )
        return contrib

    async def reverse_contribution(
        self,
        db: AsyncSession,
        contribution_id: uuid.UUID,
        reason: str,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> Contribution:
        stmt = select(Contribution).where(Contribution.id == contribution_id).with_for_update()
        contrib = (await db.execute(stmt)).scalar_one_or_none()
        if not contrib:
            raise NotFoundError(f"Contribution '{contribution_id}' not found.")
        if contrib.status == ContributionStatus.DISPUTED.value:
            return contrib

        if contrib.journal_entry_id:
            funds = await _allocation_funds(db)
            for fund in funds:
                portion = contrib.member_amount if fund.fund_type == "MEMBER_EQUITY" else contrib.operating_amount
                if fund.current_balance < portion:
                    raise BusinessValidationError("Reconcile the affected fund before reversing this contribution.")
            from app.models import BankStatementLine
            from app.services.controls import require_signoff,bind_signoff
            linked=await db.scalar(select(BankStatementLine.id).where(
                (BankStatementLine.reconciled_journal_entry_id==contrib.journal_entry_id)|(BankStatementLine.journal_entry_id==contrib.journal_entry_id)))
            if linked:
                raise BusinessValidationError("A cleared statement needs a bank correction. Do not reverse its contribution separately.")
            approval=await require_signoff(db,user_id,"Reversal",contrib.journal_entry_id,contrib.total_amount,reason=reason)
            reversal=await ledger_service.reverse_journal_entry(
                db,
                original_entry_id=contrib.journal_entry_id,
                reason=reason,
                reversed_by=user_id,
                ip_address=ip_address,
            )
            await bind_signoff(db,user_id,approval,reversal.id)
            # Revert fund balances if funds exist
            for fund in funds:
                if fund.fund_type == "MEMBER_EQUITY":
                    fund.current_balance = fund.current_balance - contrib.member_amount
                elif fund.fund_type == "OPERATING":
                    fund.current_balance = fund.current_balance - contrib.operating_amount

        contrib.status = ContributionStatus.DISPUTED.value
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.REVERSE,
            entity_type="Contribution",
            entity_id=contrib.id,
            ip_address=ip_address,
            new_values={"reason": reason, "status": "DISPUTED"},
        )
        return contrib


contribution_service = ContributionService()
