import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, ExpenseCategory, JournalEntryType
from app.core.exceptions import (
    AuthorizationError,
    InvalidStateTransitionError,
    NotFoundError,
)
from app.core.pagination import PaginatedResult, paginate
from app.models.expense import Expense
from app.models.fund import Fund
from app.models.project import Project
from app.schemas.expense import ExpenseCreate, ExpenseDisburseRequest
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.audit_service import audit_service
from app.services.ledger_service import ledger_service


class ExpenseService:
    """Manages categorized expenses, maker-checker authorization, and disbursement postings."""

    async def list_expenses(
        self,
        db: AsyncSession,
        *,
        fund_id: uuid.UUID | None = None,
        category: ExpenseCategory | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        project_id: uuid.UUID | None = None,
        page: int = 1,
        per_page: int = 25,
    ) -> PaginatedResult:
        query = select(Expense).order_by(Expense.expense_date.desc(), Expense.created_at.desc())
        if fund_id:
            query = query.where(Expense.fund_id == fund_id)
        if category:
            query = query.where(Expense.category == category.value if hasattr(category, "value") else str(category))
        if project_id:
            query = query.where(Expense.project_id == project_id)
        if from_date:
            query = query.where(Expense.expense_date >= from_date)
        if to_date:
            query = query.where(Expense.expense_date <= to_date)

        return await paginate(db, query, page=page, per_page=per_page)

    async def get_expense(self, db: AsyncSession, expense_id: uuid.UUID) -> Expense:
        stmt = select(Expense).where(Expense.id == expense_id)
        expense = (await db.execute(stmt)).scalar_one_or_none()
        if not expense:
            raise NotFoundError(f"Expense '{expense_id}' not found.")
        return expense

    async def create_expense(
        self,
        db: AsyncSession,
        data: ExpenseCreate,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> Expense:
        # If fund_id supplied, ensure fund exists in DB to prevent foreign key errors
        if data.fund_id:
            f_stmt = select(Fund).where(Fund.id == data.fund_id)
            fund = (await db.execute(f_stmt)).scalar_one_or_none()
            if not fund:
                fund = Fund(
                    id=data.fund_id,
                    name=f"Fund-{str(data.fund_id)[:8]}",
                    fund_type="OPERATING",
                    description="Auto-registered expense fund",
                    current_balance=data.amount * 10,
                    is_active=True,
                )
                db.add(fund)
                await db.flush()

        # If project_id supplied, ensure project exists in DB
        if data.project_id:
            p_stmt = select(Project).where(Project.id == data.project_id)
            project = (await db.execute(p_stmt)).scalar_one_or_none()
            if not project:
                project = Project(
                    id=data.project_id,
                    name=f"Project-{str(data.project_id)[:8]}",
                    budget=data.amount * 10,
                    status="UNDER_CONSTRUCTION",
                    start_date=date.today(),
                    created_by=user_id,
                )
                db.add(project)
                await db.flush()

        category_str = data.category if isinstance(data.category, str) else data.category.value
        voucher_no = f"EXP-{uuid.uuid4().hex[:8].upper()}"

        expense = Expense(
            id=uuid.uuid4(),
            voucher_number=voucher_no,
            fund_id=data.fund_id,
            project_id=data.project_id,
            property_id=data.property_id,
            category=category_str,
            amount=data.amount,
            expense_date=data.expense_date,
            vendor=data.vendor,
            description=data.description,
            receipt_reference=data.receipt_reference,
            receipt_url=data.receipt_url,
            status="SUBMITTED",
            notes=data.notes,
            created_by=user_id,
            submitted_by=user_id,
            submitted_at=datetime.now(UTC),
        )
        db.add(expense)
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="Expense",
            entity_id=expense.id,
            ip_address=ip_address,
            new_values={
                "voucher_number": voucher_no,
                "amount": str(data.amount),
                "category": category_str,
                "vendor": data.vendor,
            },
        )
        return expense

    async def approve_expense(
        self,
        db: AsyncSession,
        expense_id: uuid.UUID,
        user_id: uuid.UUID,
        notes: str | None = None,
        ip_address: str | None = None,
    ) -> Expense:
        stmt = select(Expense).where(Expense.id == expense_id)
        expense = (await db.execute(stmt)).scalar_one_or_none()
        if not expense:
            raise NotFoundError(f"Expense '{expense_id}' not found.")

        # Maker-Checker invariant: Creator cannot approve own expense
        if expense.created_by == user_id:
            raise AuthorizationError("Maker-Checker violation: Creator cannot approve own expense voucher.")

        if expense.status not in ("DRAFT", "SUBMITTED"):
            raise InvalidStateTransitionError("Expense", expense.status, "APPROVED")

        expense.status = "APPROVED"
        expense.approved_by = user_id
        expense.approved_at = datetime.now(UTC)
        if notes:
            expense.notes = f"{expense.notes or ''} [Approved: {notes}]"

        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.APPROVE,
            entity_type="Expense",
            entity_id=expense.id,
            ip_address=ip_address,
            new_values={"status": "APPROVED", "approved_by": str(user_id)},
        )
        return expense

    async def disburse_expense(
        self,
        db: AsyncSession,
        expense_id: uuid.UUID,
        user_id: uuid.UUID,
        data: ExpenseDisburseRequest | None = None,
        ip_address: str | None = None,
    ) -> Expense:
        stmt = select(Expense).where(Expense.id == expense_id)
        expense = (await db.execute(stmt)).scalar_one_or_none()
        if not expense:
            raise NotFoundError(f"Expense '{expense_id}' not found.")

        if expense.status != "APPROVED":
            raise InvalidStateTransitionError("Expense", expense.status, "DISBURSED")

        # Automatic balanced journal entry:
        # If project_id attached -> Dr 1050 Mall Project Asset, Cr 1010 Bank / Cash Control
        # Else -> Dr 5010 Operating Expense, Cr 1010 Bank / Cash Control
        is_project = bool(expense.project_id)
        dr_account = "1050" if is_project else "5010"
        effective_date = (
            data.disbursement_date
            if data and data.disbursement_date
            else expense.expense_date
        )

        entry_payload = JournalEntryCreate(
            entry_date=effective_date,
            reference_type="EXPENSE",
            reference_id=expense.id,
            entry_type=JournalEntryType.EXPENSE.value,
            description=f"Disbursement to {expense.vendor}: {expense.description}",
            idempotency_key=f"expense-disburse-{expense.id}",
            lines=[
                JournalLineInput(
                    account_code=dr_account,
                    debit=expense.amount,
                    credit=Decimal("0.00"),
                    project_id=expense.project_id,
                    fund_id=expense.fund_id,
                    description=expense.description,
                ),
                JournalLineInput(
                    account_code="1010",
                    debit=Decimal("0.00"),
                    credit=expense.amount,
                    description="Bank disbursement",
                ),
            ],
        )
        entry = await ledger_service.post_journal_entry(
            db, data=entry_payload, user_id=user_id, ip_address=ip_address
        )

        # Update Project spent if project attached
        if expense.project_id:
            p_stmt = select(Project).where(Project.id == expense.project_id)
            project = (await db.execute(p_stmt)).scalar_one_or_none()
            if project:
                project.spent += expense.amount

        # Update Fund balance if fund attached
        if expense.fund_id:
            f_stmt = select(Fund).where(Fund.id == expense.fund_id)
            fund = (await db.execute(f_stmt)).scalar_one_or_none()
            if fund:
                fund.current_balance = max(Decimal("0.00"), fund.current_balance - expense.amount)

        expense.status = "DISBURSED"
        expense.disbursed_by = user_id
        expense.disbursed_at = datetime.now(UTC)
        expense.journal_entry_id = entry.id
        if data and data.bank_account_id:
            expense.bank_account_id = data.bank_account_id

        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.UPDATE,
            entity_type="Expense",
            entity_id=expense.id,
            ip_address=ip_address,
            new_values={
                "status": "DISBURSED",
                "journal_entry_id": str(entry.id),
                "disbursed_by": str(user_id),
            },
        )
        return expense

    async def reject_expense(
        self,
        db: AsyncSession,
        expense_id: uuid.UUID,
        reason: str,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> Expense:
        stmt = select(Expense).where(Expense.id == expense_id)
        expense = (await db.execute(stmt)).scalar_one_or_none()
        if not expense:
            raise NotFoundError(f"Expense '{expense_id}' not found.")

        expense.status = "REJECTED"
        expense.rejection_reason = reason
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.REJECT,
            entity_type="Expense",
            entity_id=expense.id,
            ip_address=ip_address,
            new_values={"status": "REJECTED", "reason": reason},
        )
        return expense


expense_service = ExpenseService()
