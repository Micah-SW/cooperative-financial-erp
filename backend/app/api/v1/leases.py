"""
Commercial Property Leases & Rent Invoicing API Router.

Manages commercial shop leases, security deposit liabilities (Account 2030),
monthly rent invoices, and rent collection posting to Union Rental Revenue (Account 4020).
Strictly adheres to UBR-3: 100% union property revenue; zero member dividends.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.core.exceptions import NotFoundException
from app.models.rental import Lease, RentInvoice
from app.models.user import User
from app.schemas.capability_expansion import (
    LeaseCreate,
    LeaseResponse,
    RentInvoicePayRequest,
    RentInvoiceResponse,
    SecurityDepositRecordRequest,
)
from app.services.lease_service import lease_service

router = APIRouter()


@router.post("", response_model=LeaseResponse, status_code=status.HTTP_201_CREATED)
async def create_lease(
    payload: LeaseCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> LeaseResponse:
    """Create a new commercial property tenancy agreement."""
    lease = await lease_service.create_lease(db, payload, current_user.id)
    await db.commit()
    return LeaseResponse.model_validate(lease)


@router.get("", response_model=list[LeaseResponse])
async def list_leases(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[LeaseResponse]:
    """List commercial leases."""
    stmt = select(Lease).order_by(Lease.created_at.desc())
    if status_filter:
        stmt = stmt.where(Lease.status == status_filter)
    leases = (await db.execute(stmt)).scalars().all()
    return [LeaseResponse.model_validate(l) for l in leases]


@router.get("/{lease_id}", response_model=LeaseResponse)
async def get_lease(
    lease_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LeaseResponse:
    """Retrieve details of a commercial lease agreement."""
    stmt = select(Lease).where(Lease.id == lease_id)
    lease = (await db.execute(stmt)).scalar_one_or_none()
    if not lease:
        raise NotFoundException("Lease not found.")
    return LeaseResponse.model_validate(lease)


@router.post("/{lease_id}/security-deposit", response_model=LeaseResponse)
async def record_security_deposit(
    lease_id: uuid.UUID,
    payload: SecurityDepositRecordRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.CASHIER)),
    db: AsyncSession = Depends(get_db),
) -> LeaseResponse:
    """Record receipt of tenant security deposit (Dr 1010 Bank, Cr 2030 Tenant Deposit Liability)."""
    lease = await lease_service.record_security_deposit(
        db,
        lease_id=lease_id,
        bank_account_id=payload.bank_account_id,
        payment_date=payload.payment_date,
        bank_reference=payload.bank_reference,
        user_id=current_user.id,
    )
    await db.commit()
    return LeaseResponse.model_validate(lease)


@router.post("/{lease_id}/invoices/generate", response_model=RentInvoiceResponse, status_code=status.HTTP_201_CREATED)
async def generate_rent_invoice(
    lease_id: uuid.UUID,
    period_label: str = Query(...),
    due_date: date = Query(...),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> RentInvoiceResponse:
    """Generate monthly rent invoice for a commercial lease."""
    invoice = await lease_service.generate_monthly_rent_invoices(
        db, lease_id=lease_id, period_label=period_label, due_date=due_date, user_id=current_user.id
    )
    await db.commit()
    return RentInvoiceResponse.model_validate(invoice)


@router.get("/{lease_id}/invoices", response_model=list[RentInvoiceResponse])
async def list_lease_invoices(
    lease_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RentInvoiceResponse]:
    """List rent invoices issued for a lease."""
    stmt = select(RentInvoice).where(RentInvoice.lease_id == lease_id).order_by(RentInvoice.due_date.desc())
    invoices = (await db.execute(stmt)).scalars().all()
    return [RentInvoiceResponse.model_validate(i) for i in invoices]


@router.post("/invoices/{invoice_id}/pay", response_model=RentInvoiceResponse)
async def pay_rent_invoice(
    invoice_id: uuid.UUID,
    payload: RentInvoicePayRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.CASHIER)),
    db: AsyncSession = Depends(get_db),
) -> RentInvoiceResponse:
    """
    Record rent payment against invoice.
    Double-entry posting: Dr 1010 Bank, Cr 4020 Rental Income (member_id = NULL).
    """
    invoice = await lease_service.record_rent_payment(
        db,
        invoice_id=invoice_id,
        amount=payload.amount,
        payment_date=payload.payment_date,
        bank_reference=payload.bank_reference,
        user_id=current_user.id,
        bank_account_id=payload.bank_account_id,
    )
    await db.commit()
    return RentInvoiceResponse.model_validate(invoice)
