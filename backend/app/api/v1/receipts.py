"""
Cryptographic Digital Receipts API Router.

Issues tamper-evident receipts for verified contributions with SHA-256 HMAC
signatures, QR code payloads, and public verification endpoints.
"""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, require_role
from app.core.enums import UserRole
from app.models.user import User
from app.schemas.capability_expansion import (
    DigitalReceiptResponse,
    ReceiptVerifyResponse,
)
from app.services.receipt_service import receipt_service

router = APIRouter()


@router.post(
    "/contribution/{contribution_id}/generate",
    response_model=DigitalReceiptResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_receipt(
    contribution_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.CASHIER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> DigitalReceiptResponse:
    """Issue cryptographic digital receipt for a verified contribution."""
    receipt = await receipt_service.generate_digital_receipt(db, contribution_id, user_id=current_user.id)
    await db.commit()
    return receipt


@router.get("/verify/{receipt_number}", response_model=ReceiptVerifyResponse)
async def verify_receipt(
    receipt_number: str,
    db: AsyncSession = Depends(get_db),
) -> ReceiptVerifyResponse:
    """Verify cryptographic authenticity and integrity of a digital receipt (publicly auditable)."""
    result = await receipt_service.verify_digital_receipt(db, receipt_number)
    return ReceiptVerifyResponse(is_valid=result.is_valid, receipt_number=result.receipt_number, status=result.status)


@router.get("/{receipt_number}", response_model=ReceiptVerifyResponse)
async def get_receipt(
    receipt_number: str,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.CASHIER, UserRole.TREASURER, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> ReceiptVerifyResponse:
    """Retrieve verified receipt details."""
    return await receipt_service.verify_digital_receipt(db, receipt_number)
