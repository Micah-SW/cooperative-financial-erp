"""
Secure Document Vault Service.

Provides military-grade AES-256-GCM encryption with 96-bit random IV and 128-bit tag,
SHA-256 cryptographic integrity checksums, and strict RBAC authorization for storing
and retrieving confidential cooperative documents (board minutes, contracts, KYC files).
"""

import hashlib
import os
import uuid
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.core.audit import log_audit_event
from app.core.enums import AuditAction, UserRole
from app.core.exceptions import AuthorizationError, NotFoundException, ValidationError
from app.models.document_vault import DocumentVault
from app.models.user import User


class DocumentVaultService:
    """Service managing encrypted document upload, retrieval, and access control."""

    def __init__(self) -> None:
        self.storage_base_dir = Path("storage/vault")
        self.storage_base_dir.mkdir(parents=True, exist_ok=True)

    def _get_encryption_key(self) -> bytes:
        """Derive 256-bit AES key from secret key configuration."""
        secret = os.environ.get("COOP_VAULT_MASTER_KEY") or getattr(settings, "SECRET_KEY", "coop-master-vault-secret-key-32b!")
        return hashlib.sha256(secret.encode("utf-8")).digest()

    def _check_access(self, doc: DocumentVault, user: User) -> None:
        """Enforce Role-Based Access Control on document classification."""
        user_role = user.role.value if hasattr(user.role, "value") else str(user.role)

        # Admin has universal access
        if user_role == UserRole.ADMIN.value:
            return

        # Specific RBAC rules
        if doc.entity_type in ("BOARD_RESOLUTION", "MEETING_MINUTES"):
            if user_role in (UserRole.AUDITOR.value, UserRole.TREASURER.value, UserRole.OFFICER.value):
                return
            raise AuthorizationError(f"Access to {doc.entity_type} requires administrative or board roles.")

        elif doc.entity_type in ("LEASE_AGREEMENT", "CONTRACTOR_CONTRACT"):
            if user_role in (UserRole.OFFICER.value, UserRole.TREASURER.value, UserRole.AUDITOR.value):
                return
            raise AuthorizationError(f"Access to {doc.entity_type} requires authorized staff roles.")

        elif doc.entity_type == "AUDIT_REPORT":
            if user_role == UserRole.AUDITOR.value:
                return
            raise AuthorizationError("Access to AUDIT_REPORT requires Auditor role.")

        elif doc.entity_type == "MEMBER_KYC":
            # Accessible to Admin or the bound Member
            if user_role == UserRole.MEMBER.value and user.member_id and user.member_id == doc.entity_id:
                return
            raise AuthorizationError("Access to MEMBER_KYC requires ownership or administrative privileges.")

        else:
            if user_role in (UserRole.OFFICER.value, UserRole.TREASURER.value, UserRole.AUDITOR.value):
                return
            raise AuthorizationError("Unauthorized document access.")

    async def store_document(
        self,
        db: AsyncSession,
        entity_type: str,
        entity_id: uuid.UUID,
        filename: str,
        content_type: str,
        data: bytes,
        user: User,
        is_confidential: bool = True,
    ) -> DocumentVault:
        """
        Encrypt and store document using AES-256-GCM.
        Generates 96-bit random IV, encrypts data with 128-bit tag,
        and computes SHA-256 integrity checksum over the unencrypted plaintext.
        """
        valid_types = {
            "BOARD_RESOLUTION",
            "MEETING_MINUTES",
            "LEASE_AGREEMENT",
            "CONTRACTOR_CONTRACT",
            "MEMBER_KYC",
            "AUDIT_REPORT",
        }
        if entity_type not in valid_types:
            raise ValidationError(f"Invalid document entity_type '{entity_type}'. Must be one of {valid_types}.")

        if len(data) > 10 * 1024 * 1024:
            raise ValidationError("Documents must be 10 MiB or smaller.")
        if len(filename) > 255 or len(content_type) > 100 or any(ord(c) < 32 for c in filename):
            raise ValidationError("Invalid document name or media type.")
        if not data:
            raise ValidationError("Document content cannot be empty.")

        # Compute unencrypted SHA-256
        sha256_hash = hashlib.sha256(data).hexdigest()

        # Generate 96-bit (12 bytes) IV
        iv = os.urandom(12)
        aesgcm = AESGCM(self._get_encryption_key())
        # Encrypt with AES-256-GCM (returns ciphertext + 16-byte tag)
        ciphertext = aesgcm.encrypt(iv, data, entity_type.encode("utf-8"))

        # Save to storage: iv + ciphertext
        doc_id = uuid.uuid4()
        file_path = self.storage_base_dir / f"{doc_id}.enc"

        doc = DocumentVault(
            id=doc_id,
            entity_type=entity_type,
            entity_id=entity_id,
            filename=filename,
            content_type=content_type,
            file_size_bytes=len(data),
            sha256_checksum=sha256_hash,
            encryption_algorithm="AES-256-GCM",
            storage_path=str(file_path),
            is_confidential=is_confidential,
            uploaded_by=user.id,
        )
        self._check_access(doc, user)
        db.add(doc)
        await db.flush()
        file_path.write_bytes(iv + ciphertext)

        await log_audit_event(
            db=db,
            user_id=user.id,
            action=AuditAction.CREATE,
            entity_type="DOCUMENT_VAULT",
            entity_id=doc.id,
            after_state={
                "filename": filename,
                "entity_type": entity_type,
                "entity_id": str(entity_id),
                "checksum": sha256_hash,
                "size": len(data),
            },
        )
        return doc

    async def get_document_metadata(self, db: AsyncSession, doc_id: uuid.UUID, user: User) -> DocumentVault:
        """Fetch document metadata with access control."""
        stmt = select(DocumentVault).options(selectinload(DocumentVault.uploader)).where(DocumentVault.id == doc_id)
        doc = (await db.execute(stmt)).scalar_one_or_none()
        if not doc:
            raise NotFoundException("Document not found.")

        self._check_access(doc, user)
        return doc

    async def retrieve_document(
        self, db: AsyncSession, doc_id: uuid.UUID, user: User
    ) -> tuple[DocumentVault, bytes]:
        """
        Decrypt and retrieve document.
        Validates AES-256-GCM authentication tag and SHA-256 plaintext integrity.
        """
        doc = await self.get_document_metadata(db, doc_id, user)

        file_path = self.storage_base_dir / f"{doc.id}.enc"
        if not file_path.exists():
            raise NotFoundException("Physical document payload missing on storage.")

        raw_payload = file_path.read_bytes()
        if len(raw_payload) < 28:  # 12 bytes IV + at least 16 bytes tag
            raise ValidationError("Corrupted encrypted payload.")

        iv = raw_payload[:12]
        ciphertext = raw_payload[12:]

        aesgcm = AESGCM(self._get_encryption_key())
        try:
            decrypted = aesgcm.decrypt(iv, ciphertext, doc.entity_type.encode("utf-8"))
        except Exception as e:
            raise ValidationError("Cryptographic authentication failed. Data may have been tampered with.") from e

        # Verify integrity checksum
        actual_hash = hashlib.sha256(decrypted).hexdigest()
        if actual_hash != doc.sha256_checksum:
            raise ValidationError("SHA-256 integrity checksum mismatch on decrypted document.")

        return doc, decrypted

    async def list_documents_for_entity(
        self, db: AsyncSession, entity_type: str, entity_id: uuid.UUID, user: User
    ) -> list[DocumentVault]:
        """List documents bound to an entity with access control filtering."""
        stmt = (
            select(DocumentVault)
            .options(selectinload(DocumentVault.uploader))
            .where(DocumentVault.entity_type == entity_type, DocumentVault.entity_id == entity_id)
            .order_by(DocumentVault.uploaded_at.desc())
        )
        result = await db.execute(stmt)
        docs = list(result.scalars().all())

        accessible = []
        for d in docs:
            try:
                self._check_access(d, user)
                accessible.append(d)
            except AuthorizationError:
                continue

        return accessible


document_vault_service = DocumentVaultService()
