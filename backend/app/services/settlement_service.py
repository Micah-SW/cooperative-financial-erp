"""
Settlement Service — Decoupled Aggregate Management & Policy Quarantine Gates.

Module: Member / Finance
Responsibilities:
    - Decoupled member settlement lifecycle (independent of Member.status)
    - Maker-checker authorization guard (approved_by != created_by)
    - Policy quarantine enforcement:
        - UBR-1: Fail closed on missing/unapproved payout amount
        - UBR-8: Fail closed on partial withdrawals if PARTIAL_WITHDRAWAL_ALLOWED is disabled
    - Symmetrical balanced journal entry creation on disbursement via ledger_service
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import audit_service
from app.core.enums import AuditAction, SettlementStatus, SettlementType
from app.core.exceptions import (
    AuthorizationError,
    BusinessValidationError,
    InvalidStateTransitionError,
    NotFoundError,
)
from app.models.member import Member
from app.models.settlement import MemberSettlement
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.schemas.settlement import (
    SettlementCreateRequest,
    SettlementDisburseRequest,
)
from app.services.config_service import config_service
from app.services.ledger_service import ledger_service


class SettlementService:
    """Manages member settlements with strict policy quarantine enforcement."""

    async def create_settlement(
        self,
        db: AsyncSession,
        data: SettlementCreateRequest,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> MemberSettlement:
        """
        Create a new decoupled member settlement record in PENDING_APPROVAL status.

        Guarantees:
            - Member must exist.
            - UBR-8: Partial withdrawals fail closed unless PARTIAL_WITHDRAWAL_ALLOWED is explicitly True.
            - UBR-1: Payout amount must be explicitly specified (no automated calculation).
            - Independent of Member.status (does NOT exit member or modify member status).
        """
        # 1. Verify Member Exists
        member = await db.get(Member, data.member_id)
        if not member:
            raise NotFoundError(f"Member with id {data.member_id} not found")

        # 2. UBR-8 Quarantine: Partial Withdrawal Gating
        if data.settlement_type == SettlementType.PARTIAL_WITHDRAWAL:
            is_allowed = False
            try:
                config_entry = await config_service.get(db, "PARTIAL_WITHDRAWAL_ALLOWED")
                if config_entry and config_entry.config_value:
                    is_allowed = config_entry.config_value.strip().lower() == "true"
            except NotFoundError:
                is_allowed = False

            if not is_allowed:
                raise BusinessValidationError(
                    "Partial withdrawal is quarantined and disabled by default per cooperative policy (UBR-8). "
                    "PARTIAL_WITHDRAWAL_ALLOWED configuration must be explicitly enabled by authorized governance resolution."
                )

        # 3. UBR-1 Quarantine: Fail-Closed Payout Formulation
        if data.total_approved_amount is None or data.total_approved_amount <= Decimal("0.00"):
            raise BusinessValidationError(
                "Settlement payout amount must be explicitly specified per UBR-1 policy quarantine. "
                "Automatic payout calculation, loss-deduction, or penalty schedules are prohibited in software."
            )

        from datetime import timedelta
        from app.services.controls import rules, today
        wait = (await rules(db)).settlement_wait_days
        earliest = today() + timedelta(days=wait)
        if wait and data.waiting_period_end_date and data.waiting_period_end_date < earliest:
            raise BusinessValidationError(f"Policy requires waiting until {earliest}.")
        settlement = MemberSettlement(
            id=uuid.uuid4(),
            member_id=data.member_id,
            settlement_type=data.settlement_type.value,
            status=SettlementStatus.PENDING_APPROVAL.value,
            total_approved_amount=data.total_approved_amount,
            paid_amount=Decimal("0.00"),
            waiting_period_end_date=data.waiting_period_end_date or (earliest if wait else None),
            notes=data.notes,
            created_by=user_id,
        )
        db.add(settlement)
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="MemberSettlement",
            entity_id=settlement.id,
            ip_address=ip_address,
            new_values={
                "member_id": str(settlement.member_id),
                "total_approved_amount": str(settlement.total_approved_amount),
                "settlement_type": settlement.settlement_type,
                "status": settlement.status,
            },
        )
        return settlement

    async def approve_settlement(
        self,
        db: AsyncSession,
        settlement_id: uuid.UUID,
        user_id: uuid.UUID,
        notes: str | None = None,
        ip_address: str | None = None,
    ) -> MemberSettlement:
        """
        Approve a pending member settlement.

        Guarantees:
            - Status must be PENDING_APPROVAL (or OPEN).
            - Maker-Checker invariant: approved_by != created_by.
            - Independent of Member.status.
        """
        settlement = await db.get(MemberSettlement, settlement_id, with_for_update=True, populate_existing=True)
        if not settlement:
            raise NotFoundError(f"Settlement '{settlement_id}' not found.")

        if settlement.status not in (SettlementStatus.PENDING_APPROVAL.value, SettlementStatus.OPEN.value):
            raise InvalidStateTransitionError("MemberSettlement", settlement.status, SettlementStatus.APPROVED.value)

        from app.services.controls import finance_reviewer
        await finance_reviewer(db,user_id)
        # Maker-Checker Invariant: No self-approval
        if settlement.created_by == user_id:
            raise AuthorizationError(
                "Maker-checker violation: Settlement approver cannot be the same user who initiated it."
            )

        old_status = settlement.status
        settlement.status = SettlementStatus.APPROVED.value
        settlement.approved_by = user_id
        settlement.approved_at = datetime.now(UTC)
        if notes:
            settlement.notes = f"{settlement.notes}\n[Approval]: {notes}" if settlement.notes else f"[Approval]: {notes}"

        await db.flush()
        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.APPROVE,
            entity_type="MemberSettlement",
            entity_id=settlement.id,
            ip_address=ip_address,
            old_values={"status": old_status},
            new_values={"status": settlement.status, "approved_by": str(user_id)},
        )
        return settlement

    async def disburse_settlement(
        self,
        db: AsyncSession,
        settlement_id: uuid.UUID,
        data: SettlementDisburseRequest,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> MemberSettlement:
        """
        Disburse funds against an approved settlement and post balanced journal entry to the ledger.

        Guarantees:
            - Status must be APPROVED or PARTIALLY_PAID.
            - Waiting period respected if set (UBR-1).
            - Amount does not exceed remaining approved balance.
            - Posts balanced journal entry:
                - Debit: Account 2010 (Member Refundable Control), tagged with member_id
                - Credit: Account 1010 (Bank / Cash Control)
            - Links journal_entry_id on settlement.
            - Status transitions to PARTIALLY_PAID or PAID.
            - Independent of Member.status (does NOT modify member status).
        """
        settlement = await db.get(MemberSettlement, settlement_id, with_for_update=True, populate_existing=True)
        if not settlement:
            raise NotFoundError(f"Settlement '{settlement_id}' not found.")

        if settlement.status not in (SettlementStatus.APPROVED.value, SettlementStatus.PARTIALLY_PAID.value):
            raise InvalidStateTransitionError("MemberSettlement", settlement.status, "DISBURSED")

        # UBR-1 Quarantine: Check waiting period if defined
        if settlement.waiting_period_end_date and data.payment_date < settlement.waiting_period_end_date:
            raise BusinessValidationError(
                f"Settlement disbursement cannot occur before waiting period expiration date {settlement.waiting_period_end_date} per UBR-1."
            )

        remaining_payable = settlement.total_approved_amount - settlement.paid_amount
        if data.amount > remaining_payable:
            raise BusinessValidationError(
                f"Disbursement amount {data.amount} exceeds remaining approved settlement balance {remaining_payable}"
            )

        # Post balanced double-entry journal entry:
        # Dr: 2010 Member Refundable Control (tagged with member_id)
        # Cr: 1010 Bank / Cash Control
        import hashlib
        from app.models import Fund, JournalEntry
        reference = data.bank_reference.strip().upper()
        if not reference:
            raise BusinessValidationError("Bank reference is required.")
        idempotency_key = "settlement:" + hashlib.sha256(reference.encode()).hexdigest()
        if await db.scalar(select(JournalEntry.id).where(JournalEntry.idempotency_key == idempotency_key)):
            raise BusinessValidationError("This settlement bank reference has already been used.")
        from app.services.controls import require_signoff, bind_signoff
        approval = await require_signoff(db,user_id,"Settlement",settlement.id,data.amount,bank=data.bank_account_id,reference=reference,posting=data.payment_date,member=settlement.member_id)
        fund = await db.scalar(select(Fund).where(Fund.fund_type=="MEMBER_EQUITY", Fund.is_active.is_(True)).with_for_update())
        if fund:
            if fund.current_balance < data.amount:
                raise BusinessValidationError("Member fund balance is insufficient.")
            fund.current_balance -= data.amount
        lines = [
            JournalLineInput(
                account_code="2010",
                debit=data.amount,
                credit=Decimal("0.00"),
                member_id=settlement.member_id,
                description=f"Member settlement payout - Ref: {data.bank_reference}",
            ),
            JournalLineInput(
                account_code="1010",
                debit=Decimal("0.00"),
                credit=data.amount,
                bank_account_id=data.bank_account_id,
                description=f"Bank disbursement for member settlement - Ref: {data.bank_reference}",
            ),
        ]

        entry_create = JournalEntryCreate(
            entry_date=data.payment_date,
            reference_type="MEMBER_SETTLEMENT",
            reference_id=settlement.id,
            entry_type="STANDARD",
            description=f"Settlement payout disbursement ({settlement.settlement_type})",
            lines=lines,
            idempotency_key=idempotency_key,
        )

        journal_entry = await ledger_service.post_journal_entry(
            db=db,
            data=entry_create,
            user_id=user_id,
            ip_address=ip_address,
        )

        old_paid = settlement.paid_amount
        settlement.paid_amount += data.amount
        await bind_signoff(db,user_id,approval,journal_entry.id)
        settlement.journal_entry_id = journal_entry.id
        settlement.disbursed_by = user_id
        settlement.paid_at = datetime.now(UTC)

        if settlement.paid_amount == settlement.total_approved_amount:
            settlement.status = SettlementStatus.PAID.value
        else:
            settlement.status = SettlementStatus.PARTIALLY_PAID.value

        await db.flush()
        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.UPDATE,
            entity_type="MemberSettlement",
            entity_id=settlement.id,
            ip_address=ip_address,
            old_values={"paid_amount": str(old_paid)},
            new_values={
                "paid_amount": str(settlement.paid_amount),
                "status": settlement.status,
                "journal_entry_id": str(journal_entry.id),
            },
        )
        return settlement

    async def get_settlement(
        self,
        db: AsyncSession,
        settlement_id: uuid.UUID,
    ) -> MemberSettlement:
        """Get settlement by ID with member relationship loaded."""
        stmt = (
            select(MemberSettlement)
            .options(selectinload(MemberSettlement.member))
            .where(MemberSettlement.id == settlement_id)
        )
        settlement = (await db.execute(stmt)).scalar_one_or_none()
        if not settlement:
            raise NotFoundError(f"Settlement '{settlement_id}' not found.")
        return settlement

    async def list_settlements(
        self,
        db: AsyncSession,
        member_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> list[MemberSettlement]:
        """List settlements with optional filters."""
        stmt = select(MemberSettlement).options(selectinload(MemberSettlement.member))
        if member_id:
            stmt = stmt.where(MemberSettlement.member_id == member_id)
        if status:
            stmt = stmt.where(MemberSettlement.status == status)
        stmt = stmt.order_by(MemberSettlement.created_at.desc())
        return list((await db.execute(stmt)).scalars().all())


settlement_service = SettlementService()
