import uuid
from datetime import UTC, date, datetime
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
from app.models.bank_account import BankAccount
from app.models.bank_statement_line import BankStatementLine
from app.models.contribution import Contribution
from app.models.member import Member
from app.models.rental import RentalUnit
from app.models.fund import Fund
from app.services.contribution_service import _allocation_funds
from app.schemas.bank import (
    BankAccountCreate,
    SuspenseDepositCreate,
    SuspenseReconcileRequest,
)
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.audit_service import audit_service
from app.services.ledger_service import ledger_service


class BankReconciliationService:
    """Manages bank accounts, statement import, suspense holding, and reconciliation."""

    async def list_bank_accounts(self, db: AsyncSession) -> list[BankAccount]:
        stmt = select(BankAccount).where(BankAccount.is_active.is_(True))
        return list((await db.execute(stmt)).scalars().all())

    async def list_suspense(
        self, db: AsyncSession, status_filter: str | None = None
    ) -> list[BankStatementLine]:
        stmt = select(BankStatementLine)
        if status_filter:
            stmt = stmt.where(BankStatementLine.status == status_filter)
        stmt = stmt.order_by(BankStatementLine.statement_date.desc(), BankStatementLine.created_at.desc())
        return list((await db.execute(stmt)).scalars().all())

    async def create_bank_account(
        self,
        db: AsyncSession,
        data: BankAccountCreate,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> BankAccount:
        account = BankAccount(
            id=uuid.uuid4(),
            bank_name=data.bank_name,
            account_number=data.account_number,
            account_holder=data.account_holder,
            branch=data.branch,
            account_id=data.account_id,
            is_active=True,
        )
        db.add(account)
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="BankAccount",
            entity_id=account.id,
            ip_address=ip_address,
            new_values={
                "bank_name": account.bank_name,
                "account_number": account.account_number,
                "account_holder": account.account_holder,
                "branch": account.branch,
            },
        )
        return account

    async def park_suspense_deposit(
        self,
        db: AsyncSession,
        data: SuspenseDepositCreate,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> BankStatementLine:
        stmt_dup = select(BankStatementLine).where(BankStatementLine.bank_reference == data.bank_reference)
        if (await db.execute(stmt_dup)).scalar_one_or_none():
            raise DuplicateError(f"Bank reference '{data.bank_reference}' already recorded.")

        suspense_id = uuid.uuid4()
        effective_date = data.statement_date or data.deposit_date or date.today()

        # Automatic Balanced Ledger Posting:
        # Dr 1010 Bank / Cash Control (amount)
        # Cr 2090 Suspense Account (amount)
        entry_payload = JournalEntryCreate(
            entry_date=effective_date,
            reference_type="BANK_SUSPENSE",
            reference_id=suspense_id,
            entry_type=JournalEntryType.STANDARD.value,
            description=f"Unreferenced bank inflow parked in suspense: {data.bank_reference} ({data.narrative or ''})",
            idempotency_key=f"bank-suspense-{data.bank_reference}",
            lines=[
                JournalLineInput(
                    account_code="1010",
                    debit=data.amount,
                    credit=Decimal("0.00"),
                    description="Bank deposit receipt",
                ),
                JournalLineInput(
                    account_code="2090",
                    debit=Decimal("0.00"),
                    credit=data.amount,
                    description="Suspense liability parking",
                ),
            ],
        )
        entry = await ledger_service.post_journal_entry(
            db, data=entry_payload, user_id=user_id, ip_address=ip_address
        )

        suspense = BankStatementLine(
            id=suspense_id,
            bank_reference=data.bank_reference,
            amount=data.amount,
            statement_date=effective_date,
            narrative=data.narrative,
            status="SUSPENSE",
            journal_entry_id=entry.id,
            created_by=user_id,
        )
        db.add(suspense)
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="BankSuspenseDeposit",
            entity_id=suspense.id,
            ip_address=ip_address,
            new_values={"amount": str(data.amount), "bank_ref": data.bank_reference},
        )
        return suspense

    async def reconcile_suspense(
        self,
        db: AsyncSession,
        suspense_id: uuid.UUID,
        data: SuspenseReconcileRequest,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> BankStatementLine:
        stmt = select(BankStatementLine).where(BankStatementLine.id == suspense_id).with_for_update()
        suspense = (await db.execute(stmt)).scalar_one_or_none()
        if not suspense:
            raise NotFoundError(f"Suspense record '{suspense_id}' not found.")
        if suspense.status != "SUSPENSE":
            raise InvalidStateTransitionError("BankStatementLine", suspense.status, "RECONCILED")

        # Balancing reclassification posting clears Account 2090
        lines = [
            JournalLineInput(
                account_code="2090",
                debit=suspense.amount,
                credit=Decimal("0.00"),
                description=f"Clearing suspense {suspense.bank_reference}",
            )
        ]

        if data.member_id and (data.unit_id or data.property_id):
            raise BusinessValidationError("Choose either member contributions or rent.")
        allocations = {}
        if data.member_id:
            m_stmt = select(Member).where(Member.id == data.member_id)
            member = (await db.execute(m_stmt)).scalar_one_or_none()
            if not member or (member.status != MemberStatus.ACTIVE.value and member.status != MemberStatus.ACTIVE):
                raise BusinessValidationError("Cannot reconcile to invalid or inactive member.")

            split_member = data.split_member_amount
            split_operating = data.split_operating_amount
            if split_member is None or split_operating is None or min(split_member, split_operating) < 0:
                raise BusinessValidationError("Enter both non-negative split amounts.")
            if (split_member + split_operating) != suspense.amount:
                raise BusinessValidationError(
                    f"Split sum ({split_member + split_operating}) != suspense amount ({suspense.amount})"
                )

            if split_member:
                lines.append(JournalLineInput(
                    account_code="2010", debit=Decimal("0.00"), credit=split_member,
                    member_id=data.member_id, description="Member refundable equity",
                ))
            if split_operating:
                lines.append(JournalLineInput(
                    account_code="4010", debit=Decimal("0.00"), credit=split_operating,
                    description="Operating contribution",
                ))
            for fund in await _allocation_funds(db):
                allocations[fund] = split_member if fund.fund_type == "MEMBER_EQUITY" else split_operating
            # Also create corresponding verified Contribution record
            contrib = Contribution(
                id=uuid.uuid4(),
                member_id=data.member_id,
                contribution_date=suspense.statement_date,
                member_amount=split_member,
                operating_amount=split_operating,
                total_amount=suspense.amount,
                bank_reference=f"{suspense.bank_reference}-REC",
                period_label="Reconciled Suspense",
                status=ContributionStatus.VERIFIED.value,
                notes=f"Reconciled from suspense slip {data.resolved_by_slip or ''}",
                verified_by=user_id,
                verified_at=datetime.now(UTC),
                created_by=user_id,
            )
            db.add(contrib)

        elif data.property_id or data.unit_id:
            unit = await db.get(RentalUnit, data.unit_id) if data.unit_id else None
            if not unit or (data.property_id and unit.property_id != data.property_id):
                raise BusinessValidationError("Choose a rental unit belonging to the selected property.")
            rental = await db.scalar(select(Fund).where(Fund.fund_type == "RENTAL_INCOME", Fund.is_active.is_(True)).with_for_update())
            if rental:
                allocations[rental] = suspense.amount
            lines.append(
                JournalLineInput(
                    account_code="4020",
                    debit=Decimal("0.00"),
                    credit=suspense.amount,
                    description="Commercial rental revenue (Union)",
                )
            )
        else:
            raise BusinessValidationError("Choose a member or a rental unit before clearing a deposit.")

        clearing_payload = JournalEntryCreate(
            entry_date=date.today(),
            reference_type="SUSPENSE_CLEARING",
            reference_id=suspense.id,
            entry_type=JournalEntryType.ADJUSTMENT.value,
            description=f"Suspense clearing for {suspense.bank_reference} via slip {data.resolved_by_slip or ''}",
            idempotency_key=f"suspense-reconcile-{suspense.id}",
            lines=lines,
        )
        clear_entry = await ledger_service.post_journal_entry(
            db, data=clearing_payload, user_id=user_id, ip_address=ip_address
        )

        for fund, amount in allocations.items():
            fund.current_balance += amount
        if data.member_id:
            contrib.journal_entry_id = clear_entry.id
        suspense.status = "RECONCILED"
        suspense.reconciled_journal_entry_id = clear_entry.id
        suspense.reconciled_to_type = "MEMBER" if data.member_id else "TENANT"
        suspense.reconciled_to_id = data.member_id or data.unit_id
        suspense.resolved_by_slip = data.resolved_by_slip
        suspense.reconciled_by = user_id
        suspense.reconciled_at = datetime.now(UTC)
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.VERIFY,
            entity_type="BankSuspenseDeposit",
            entity_id=suspense.id,
            ip_address=ip_address,
            new_values={
                "status": "RECONCILED",
                "reconciled_journal_entry_id": str(clear_entry.id),
                "resolved_by_slip": data.resolved_by_slip,
            },
        )
        return suspense


bank_service = BankReconciliationService()
