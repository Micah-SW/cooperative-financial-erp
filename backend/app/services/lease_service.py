"""
Commercial Property Lease & Rent Invoicing Engine.

Manages commercial lease lifecycles, security deposit escrow accounting (Accounts 1010 / 2030),
monthly rent invoice issuance, and UBR-3 union rental revenue collection (Accounts 1010 / 4020).
"""

import uuid
import hashlib
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import log_audit_event
from app.core.exceptions import NotFoundException, ValidationError
from app.models.ledger import Account, JournalEntry
from app.models.bank_account import BankAccount
from app.models.fund import Fund
from sqlalchemy import text
from app.models.rental import Lease, RentalUnit, RentInvoice
from app.schemas.capability_expansion import LeaseCreate
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.ledger_service import ledger_service


async def payment_key(db, account_id, reference):
    reference = reference.strip().upper()
    if not reference or len(reference) > 100:
        raise ValidationError("Provide a bank reference of at most 100 characters.")
    if account_id and not await db.scalar(select(BankAccount.id).where(
        BankAccount.id == account_id, BankAccount.is_active.is_(True)
    )):
        raise ValidationError("Choose an active bank account.")
    digest = hashlib.sha256(f"{account_id}/{reference}".encode()).hexdigest()
    key = "lease-payment-" + digest
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(4712, hashtext(:key))"), {"key": key})
    if await db.scalar(select(JournalEntry.id).where(JournalEntry.idempotency_key == key)):
        raise ValidationError("This payment reference was already recorded. Check the journal.")
    return key


class LeaseService:
    """Service for managing commercial property leases and rent invoicing."""

    async def create_lease(
        self, db: AsyncSession, lease_in: LeaseCreate, user_id: uuid.UUID
    ) -> Lease:
        """Create a new commercial property tenancy agreement."""
        unit_stmt = select(RentalUnit).where(RentalUnit.id == lease_in.rental_unit_id).with_for_update()
        unit = (await db.execute(unit_stmt)).scalar_one_or_none()
        if not unit:
            raise NotFoundException("Rental unit not found.")

        if unit.is_occupied:
            raise ValidationError(f"Rental unit {unit.unit_number} is currently marked as occupied.")

        if lease_in.lease_end and lease_in.lease_end < lease_in.lease_start:
            raise ValidationError("Lease end cannot precede the start date.")
        if db.get_bind().dialect.name == "postgresql":
            await db.execute(text("SELECT pg_advisory_xact_lock(4712, 1)"))
        # Sequence for lease number
        count_stmt = select(func.count(Lease.id))
        seq = (await db.execute(count_stmt)).scalar_one() + 1
        lease_number = f"LSE-{seq:04d}"

        lease = Lease(
            id=uuid.uuid4(),
            lease_number=lease_number,
            rental_unit_id=unit.id,
            tenant_name=lease_in.tenant_name,
            tenant_phone=lease_in.tenant_phone,
            tenant_email=lease_in.tenant_email,
            monthly_rent=lease_in.monthly_rent,
            deposit_amount=lease_in.deposit_amount,
            annual_escalation_pct=lease_in.annual_escalation_pct,
            next_escalation_date=None,
            security_deposit_status="NOT_PAID",
            lease_start=lease_in.lease_start,
            lease_end=lease_in.lease_end,
            status="ACTIVE",
            terms=lease_in.terms,
            created_by=user_id,
            created_at=datetime.now(UTC),
        )
        db.add(lease)

        # Update unit status
        unit.is_occupied = True
        unit.tenant_name = lease_in.tenant_name
        unit.tenant_phone = lease_in.tenant_phone
        unit.tenant_email = lease_in.tenant_email
        unit.monthly_rent = lease_in.monthly_rent
        unit.lease_start = lease_in.lease_start
        unit.lease_end = lease_in.lease_end

        await db.flush()
        await log_audit_event(
            db,
            user_id=user_id,
            action="CREATE",
            entity_type="Lease",
            entity_id=lease.id,
            new_values={"lease_number": lease_number, "tenant_name": lease.tenant_name},
        )
        return lease

    async def record_security_deposit(
        self,
        db: AsyncSession,
        lease_id: uuid.UUID,
        bank_account_id: uuid.UUID,
        payment_date: date,
        bank_reference: str,
        user_id: uuid.UUID,
    ) -> Lease:
        """
        Record tenant security deposit in escrow.
        Double-entry posting:
          - Debit:  1010 Bank / Cash Control
          - Credit: 2030 Tenant Security Deposit Liability
        """
        lease_stmt = select(Lease).where(Lease.id == lease_id).with_for_update()
        lease = (await db.execute(lease_stmt)).scalar_one_or_none()
        if not lease:
            raise NotFoundException("Lease not found.")

        if lease.deposit_amount <= Decimal("0.00"):
            raise ValidationError("Lease has zero security deposit specified.")

        if lease.security_deposit_status == "HELD":
            raise ValidationError("Security deposit has already been recorded for this lease.")

        if lease.security_deposit_status != "NOT_PAID" or lease.status != "ACTIVE":
            raise ValidationError("This lease cannot accept another deposit.")
        key = await payment_key(db, bank_account_id, bank_reference)
        # Ensure account 2030 exists
        acc_stmt = select(Account).where(Account.code == "2030")
        acc_2030 = (await db.execute(acc_stmt)).scalar_one_or_none()
        if not acc_2030:
            await ledger_service.initialize_chart_of_accounts(db, admin_user_id=user_id)
            acc_2030 = (await db.execute(acc_stmt)).scalar_one()

        acc_1010 = (await db.execute(select(Account).where(Account.code == "1010"))).scalar_one()

        je_in = JournalEntryCreate(
            entry_date=payment_date,
            description=f"Security deposit received for Lease {lease.lease_number} - Tenant: {lease.tenant_name}",
            reference_type="SECURITY_DEPOSIT",
            reference_id=lease.id,
            idempotency_key=key,
            lines=[
                JournalLineInput(
                    account_id=acc_1010.id,
                    debit=lease.deposit_amount,
                    credit=Decimal("0.00"),
                    bank_account_id=bank_account_id,
                    description=f"Security deposit inflow - {lease.tenant_name}",
                ),
                JournalLineInput(
                    account_id=acc_2030.id,
                    debit=Decimal("0.00"),
                    credit=lease.deposit_amount,
                    description=f"Security deposit liability - {lease.tenant_name}",
                ),
            ],
        )

        je = await ledger_service.post_journal_entry(db, je_in, user_id=user_id)
        lease.security_deposit_status = "HELD"
        lease.security_deposit_journal_id = je.id
        await db.flush()

        await log_audit_event(
            db,
            user_id=user_id,
            action="UPDATE",
            entity_type="LeaseDeposit",
            entity_id=lease.id,
            new_values={"bank_reference": bank_reference, "security_deposit_status": "HELD", "journal_entry_id": str(je.id)},
        )
        return lease

    async def generate_monthly_rent_invoices(
        self,
        db: AsyncSession,
        period_label: str,
        due_date: date,
        user_id: uuid.UUID,
        lease_id: uuid.UUID | None = None,
    ) -> list[RentInvoice] | RentInvoice:
        """Issue monthly rent invoices for all active commercial leases or a specific lease."""
        if db.get_bind().dialect.name == "postgresql":
            await db.execute(text("SELECT pg_advisory_xact_lock(4712, 2)"))
        if lease_id:
            leases_stmt = (
                select(Lease)
                .options(selectinload(Lease.rental_unit))
                .where(Lease.id == lease_id)
            )
            lse = (await db.execute(leases_stmt)).scalar_one_or_none()
            if not lse:
                raise NotFoundException("Lease not found.")
            if lse.status != "ACTIVE":
                raise ValidationError("Only active leases can be invoiced.")
            active_leases = [lse]
        else:
            leases_stmt = (
                select(Lease)
                .options(selectinload(Lease.rental_unit))
                .where(Lease.status == "ACTIVE")
            )
            active_leases = (await db.execute(leases_stmt)).scalars().all()

        date_prefix = due_date.strftime("%Y%m")
        count_stmt = select(func.count(RentInvoice.id)).where(
            RentInvoice.invoice_number.like(f"INV-{date_prefix}-%")
        )
        seq_start = (await db.execute(count_stmt)).scalar_one()

        generated: list[RentInvoice] = []
        now = datetime.now(UTC)
        existing_inv = None

        for idx, lse in enumerate(active_leases, start=1):
            # Check duplicate invoice for period
            dup_stmt = select(RentInvoice).where(
                RentInvoice.lease_id == lse.id,
                RentInvoice.period_label == period_label,
            )
            existing_inv = (await db.execute(dup_stmt)).scalar_one_or_none()
            if existing_inv:
                if lease_id:
                    return existing_inv
                continue

            inv_seq = seq_start + idx
            inv_num = f"INV-{date_prefix}-{inv_seq:04d}"

            invoice = RentInvoice(
                id=uuid.uuid4(),
                invoice_number=inv_num,
                lease_id=lse.id,
                rental_unit_id=lse.rental_unit_id,
                property_id=lse.rental_unit.property_id,
                period_label=period_label,
                rent_amount=lse.monthly_rent,
                due_date=due_date,
                status="ISSUED",
                paid_amount=Decimal("0.00"),
                created_by=user_id,
                created_at=now,
            )
            db.add(invoice)
            generated.append(invoice)

        await db.flush()
        await log_audit_event(
            db,
            user_id=user_id,
            action="CREATE",
            entity_type="RentInvoiceBatch",
            entity_id=None,
            new_values={"period_label": period_label, "invoices_generated": len(generated)},
        )
        if lease_id:
            return generated[0] if generated else existing_inv
        return generated

    async def record_rent_payment(
        self,
        db: AsyncSession,
        invoice_id: uuid.UUID,
        amount: Decimal,
        payment_date: date,
        bank_reference: str,
        user_id: uuid.UUID,
        bank_account_id: uuid.UUID | None = None,
    ) -> RentInvoice:
        """
        Record commercial rent collection against an invoice.
        Double-entry posting:
          - Debit:  1010 Bank / Cash Control
          - Credit: 4020 Rental Income (Union Revenue)

        STRICT UBR-3 QUARANTINE:
          - Credit to 4020 strictly sets member_id = None.
          - 100% union property proceeds; zero dividends to individual members.
        """
        inv_stmt = select(RentInvoice).options(selectinload(RentInvoice.lease)).where(RentInvoice.id == invoice_id).with_for_update()
        invoice = (await db.execute(inv_stmt)).scalar_one_or_none()
        if not invoice:
            raise NotFoundException("Rent invoice not found.")

        if invoice.status not in ("ISSUED", "PARTIALLY_PAID"):
            raise ValidationError("Invoice is no longer payable.")
        key = await payment_key(db, bank_account_id, bank_reference)
        remaining = invoice.rent_amount - invoice.paid_amount
        if amount <= Decimal("0.00") or amount > remaining:
            raise ValidationError(
                f"Payment amount ({amount}) must be positive and cannot exceed remaining balance ({remaining})."
            )

        acc_1010 = (await db.execute(select(Account).where(Account.code == "1010"))).scalar_one()
        acc_4020 = (await db.execute(select(Account).where(Account.code == "4020"))).scalar_one()

        je_in = JournalEntryCreate(
            entry_date=payment_date,
            description=f"Rent payment for Invoice {invoice.invoice_number} (Period: {invoice.period_label}) - Lease: {invoice.lease.lease_number}",
            reference_type="RENTAL_INCOME",
            reference_id=invoice.id,
            idempotency_key=key,
            lines=[
                JournalLineInput(
                    account_id=acc_1010.id,
                    debit=amount,
                    credit=Decimal("0.00"),
                    bank_account_id=bank_account_id,
                    description=f"Rental collection - {invoice.lease.tenant_name}",
                ),
                JournalLineInput(
                    account_id=acc_4020.id,
                    debit=Decimal("0.00"),
                    credit=amount,
                    member_id=None,  # STRICT UBR-3: Zero member dividend/equity allocation
                    description=f"Commercial rental revenue - {invoice.period_label}",
                ),
            ],
        )

        rental = await db.scalar(select(Fund).where(
            Fund.fund_type == "RENTAL_INCOME", Fund.is_active.is_(True)
        ).with_for_update())
        await ledger_service.post_journal_entry(db, je_in, user_id=user_id)
        if rental:
            rental.current_balance += amount

        invoice.paid_amount += amount
        if invoice.paid_amount == invoice.rent_amount:
            invoice.status = "PAID"
        else:
            invoice.status = "PARTIALLY_PAID"

        await db.flush()
        await log_audit_event(
            db,
            user_id=user_id,
            action="UPDATE",
            entity_type="RentInvoicePayment",
            entity_id=invoice.id,
            new_values={"bank_reference": bank_reference, "paid_amount": f"{invoice.paid_amount:.2f}", "status": invoice.status},
        )
        return invoice


lease_service = LeaseService()
