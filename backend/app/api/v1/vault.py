"""
Encrypted Document Vault API Router.

Provides secure file storage with AES-256-GCM encryption, 96-bit IV, 128-bit authentication tag,
SHA-256 integrity checksum verification, and RBAC authorization for confidential cooperative documents.
"""

import uuid
from urllib.parse import quote
from sqlalchemy import select
from app.models.document_vault import DocumentVault
from app.core.enums import UserRole
from app.core.dependencies import require_role

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.capability_expansion import DocumentVaultResponse
from app.services.document_vault_service import document_vault_service

router = APIRouter()


@router.post("/upload", response_model=DocumentVaultResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    entity_type: str = Form(...),
    entity_id: uuid.UUID = Form(...),
    is_confidential: bool = Form(default=True),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentVaultResponse:
    """
    Upload and encrypt document with AES-256-GCM.
    Enforces RBAC verification and computes unencrypted SHA-256 checksum.
    """
    content = await file.read(10 * 1024 * 1024 + 1)
    doc = await document_vault_service.store_document(
        db=db,
        entity_type=entity_type,
        entity_id=entity_id,
        filename=file.filename or "document.bin",
        content_type=file.content_type or "application/octet-stream",
        data=content,
        user=current_user,
        is_confidential=is_confidential,
    )
    await db.commit()
    return DocumentVaultResponse.model_validate(doc)


@router.get("/register", response_model=list[DocumentVaultResponse])
async def register(
    user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.AUDITOR, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
):
    allowed = ["BOARD_RESOLUTION", "MEETING_MINUTES", "LEASE_AGREEMENT", "CONTRACTOR_CONTRACT"]
    if user.role in (UserRole.ADMIN, UserRole.AUDITOR):
        allowed.append("AUDIT_REPORT")
    return list(await db.scalars(select(DocumentVault).where(DocumentVault.entity_type.in_(allowed))
                                 .order_by(DocumentVault.uploaded_at.desc())))


@router.get("/{doc_id}", response_model=DocumentVaultResponse)
async def get_document_metadata(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentVaultResponse:
    """Retrieve document metadata with role-based access verification."""
    doc = await document_vault_service.get_document_metadata(db, doc_id, current_user)
    return DocumentVaultResponse.model_validate(doc)


@router.get("/{doc_id}/download")
async def download_document(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """
    Decrypt and download document.
    Validates AES-256-GCM authentication tag and SHA-256 integrity checksum.
    """
    doc, data = await document_vault_service.retrieve_document(db, doc_id, current_user)
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(doc.filename, safe=""),
                 "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/entity/{entity_type}/{entity_id}", response_model=list[DocumentVaultResponse])
async def list_entity_documents(
    entity_type: str,
    entity_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentVaultResponse]:
    """List documents bound to an entity that the current user is authorized to access."""
    docs = await document_vault_service.list_documents_for_entity(db, entity_type, entity_id, current_user)
    return [DocumentVaultResponse.model_validate(d) for d in docs]
