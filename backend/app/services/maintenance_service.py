"""
Property Maintenance Work Order Service.

Coordinates maintenance request lifecycles (Reported -> Approved -> In Progress -> Completed),
enforces Maker-Checker segregation (approver != creator), and records operational expenses (Account 5010).
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit_event
from app.core.exceptions import AuthorizationError, NotFoundException, ValidationError
from app.models.expense import Expense, ExpenseItem
from app.models.bank_account import BankAccount
from app.models.ledger import Account
from app.models.property import Property
from app.models.rental import MaintenanceWorkOrder, RentalUnit
from app.schemas.capability_expansion import MaintenanceWorkOrderCreate
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.ledger_service import ledger_service


class MaintenanceService:
    """Service for property maintenance work order tracking and expense linkage."""

    async def create_work_order(
        self, db: AsyncSession, order_in: MaintenanceWorkOrderCreate, user_id: uuid.UUID
    ) -> MaintenanceWorkOrder:
        """Create a new maintenance work order."""
        prop_stmt = select(Property).where(Property.id == order_in.property_id)
        prop = (await db.execute(prop_stmt)).scalar_one_or_none()
        if not prop:
            raise NotFoundException("Property not found.")

        if order_in.rental_unit_id:
            unit_stmt = select(RentalUnit).where(RentalUnit.id == order_in.rental_unit_id, RentalUnit.property_id == prop.id)
            if not (await db.execute(unit_stmt)).scalar_one_or_none():
                raise NotFoundException("Rental unit not found.")

        count_stmt = select(func.count(MaintenanceWorkOrder.id))
        seq = (await db.execute(count_stmt)).scalar_one() + 1
        work_order_number = f"WO-{seq:05d}"

        work_order = MaintenanceWorkOrder(
            id=uuid.uuid4(),
            work_order_number=work_order_number,
            property_id=order_in.property_id,
            rental_unit_id=order_in.rental_unit_id,
            title=order_in.title,
            description=order_in.description,
            category=order_in.category,
            priority=order_in.priority,
            status="REPORTED",
            estimated_cost=order_in.estimated_cost,
            actual_cost=Decimal("0.00"),
            contractor_name=order_in.contractor_name,
            contractor_phone=order_in.contractor_phone,
            created_by=user_id,
            created_at=datetime.now(UTC),
        )
        db.add(work_order)
        await db.flush()

        await log_audit_event(
            db,
            user_id=user_id,
            action="CREATE",
            entity_type="MaintenanceWorkOrder",
            entity_id=work_order.id,
            new_values={"work_order_number": work_order_number, "title": work_order.title},
        )
        return work_order

    async def approve_work_order(
        self, db: AsyncSession, work_order_id: uuid.UUID, approver_id: uuid.UUID
    ) -> MaintenanceWorkOrder:
        """
        Approve maintenance work order.
        Strict Maker-Checker constraint: approver cannot be creator.
        """
        wo_stmt = select(MaintenanceWorkOrder).where(MaintenanceWorkOrder.id == work_order_id).with_for_update()
        wo = (await db.execute(wo_stmt)).scalar_one_or_none()
        if not wo:
            raise NotFoundException("Work order not found.")

        from app.services.controls import finance_reviewer
        await finance_reviewer(db,approver_id)
        if wo.created_by == approver_id:
            raise AuthorizationError("Maker-Checker violation: Creator cannot approve own work order.")

        if wo.status != "REPORTED":
            raise ValidationError(f"Work order cannot be approved from status {wo.status}.")

        wo.status = "APPROVED"
        wo.approved_by = approver_id
        wo.updated_at = datetime.now(UTC)
        await db.flush()

        await log_audit_event(
            db,
            user_id=approver_id,
            action="APPROVE",
            entity_type="MaintenanceWorkOrder",
            entity_id=wo.id,
            new_values={"status": "APPROVED", "approved_by": str(approver_id)},
        )
        return wo

    async def complete_work_order(
        self,
        db: AsyncSession,
        work_order_id: uuid.UUID,
        actual_cost: Decimal,
        bank_account_id: uuid.UUID,
        user_id: uuid.UUID,
        notes: str | None = None,
    ) -> MaintenanceWorkOrder:
        """
        Complete a maintenance work order and disburse operational expense.
        Double-entry posting:
          - Debit:  5010 Operating Expense
          - Credit: 1010 Bank / Cash Control
        """
        wo_stmt = select(MaintenanceWorkOrder).where(MaintenanceWorkOrder.id == work_order_id).with_for_update()
        wo = (await db.execute(wo_stmt)).scalar_one_or_none()
        if not wo:
            raise NotFoundException("Work order not found.")

        if wo.status not in ("APPROVED", "IN_PROGRESS"):
            raise ValidationError(f"Work order in status {wo.status} cannot be completed.")

        expense_id = None
        now = datetime.now(UTC)

        if actual_cost > Decimal("0.00"):
            if not await db.scalar(select(BankAccount.id).where(BankAccount.id == bank_account_id, BankAccount.is_active.is_(True))):
                raise ValidationError("Select an active bank account.")
            from app.services.controls import require_signoff, bind_signoff
            approval = await require_signoff(db,user_id,"Repair",wo.id,actual_cost,
                                               bank=bank_account_id,contractor=wo.contractor_name)
            from app.models import Fund
            fund = await db.scalar(select(Fund).where(Fund.fund_type=="OPERATING", Fund.is_active.is_(True)).with_for_update())
            if fund:
                if fund.current_balance < actual_cost:
                    raise ValidationError("Operating fund balance is insufficient.")
                fund.current_balance -= actual_cost
            # Create expense voucher
            expense = Expense(
                id=uuid.uuid4(),
                voucher_number=f"EXP-WO-{wo.work_order_number}",
                category="MAINTENANCE",
                fund_id=fund.id if fund else None,
                amount=actual_cost,
                expense_date=now.date(),
                vendor=wo.contractor_name or "Maintenance Contractor",
                description=f"Maintenance: {wo.title} ({wo.work_order_number})",
                property_id=wo.property_id,
                status="DISBURSED",
                bank_account_id=bank_account_id,
                created_by=wo.created_by,
                approved_by=wo.approved_by,
                approved_at=now,
                disbursed_by=user_id,
                disbursed_at=now,
                created_at=now,
            )
            db.add(expense)

            exp_item = ExpenseItem(
                id=uuid.uuid4(),
                expense_id=expense.id,
                item_description=f"Work order {wo.work_order_number}: {wo.description[:100]}",
                quantity=Decimal("1.00"),
                unit_price=actual_cost,
                total_price=actual_cost,
            )
            db.add(exp_item)

            acc_5010 = (await db.execute(select(Account).where(Account.code == "5010"))).scalar_one()
            acc_1010 = (await db.execute(select(Account).where(Account.code == "1010"))).scalar_one()

            je_in = JournalEntryCreate(
                entry_date=now.date(),
                description=f"Maintenance expense for Work Order {wo.work_order_number}",
                reference_type="EXPENSE",
                reference_id=expense.id,
                idempotency_key=f"maint-wo-{wo.id}-{now.date().isoformat()}",
                lines=[
                    JournalLineInput(
                        account_id=acc_5010.id,
                        debit=actual_cost,
                        credit=Decimal("0.00"),
                        description=f"Property maintenance: {wo.title}",
                    ),
                    JournalLineInput(
                        account_id=acc_1010.id,
                        debit=Decimal("0.00"),
                        credit=actual_cost,
                        bank_account_id=bank_account_id,
                        description=f"Disbursement for WO {wo.work_order_number}",
                    ),
                ],
            )
            je = await ledger_service.post_journal_entry(db, je_in, user_id=user_id)
            await bind_signoff(db,user_id,approval,je.id)
            expense.journal_entry_id = je.id
            expense_id = expense.id

        wo.actual_cost = actual_cost
        wo.status = "COMPLETED"
        wo.completed_at = now
        wo.expense_id = expense_id
        wo.updated_at = now
        await db.flush()

        await log_audit_event(
            db,
            user_id=user_id,
            action="UPDATE",
            entity_type="MaintenanceWorkOrderComplete",
            entity_id=wo.id,
            new_values={"notes": notes, "actual_cost": f"{actual_cost:.2f}", "status": "COMPLETED"},
        )
        return wo


maintenance_service = MaintenanceService()
