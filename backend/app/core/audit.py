"""
Audit Logging Service and Cryptographic Verification (NIST SP 800-92 / OWASP ASVS).

Responsibility:
    - Record append-only audit trail records with monotonic sequence numbering
    - SHA-256 cryptographic hash chaining across consecutive records
    - Deep recursive credential and sensitive PII redaction (JWTs, tokens, passwords, bank accounts, phones)
    - Merkle tree root computation and periodic cryptographic checkpointing
    - Independent audit trail integrity verification API
"""

import asyncio
import hashlib
import json
import logging
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction
from app.core.exceptions import BusinessValidationError
from app.core.logging import get_correlation_id
from app.core.pagination import PaginatedResult, paginate
from app.models.audit_log import AuditLog
from app.models.checkpoint import AuditCheckpoint

logger = logging.getLogger("coop_audit")

# Keys to sanitize to prevent credentials or secrets from being stored
SENSITIVE_EXACT_KEYS = {
    "password",
    "hashed_password",
    "password_hash",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "secret",
    "secret_key",
    "key",
    "api_key",
    "credential",
    "credentials",
    "old_password",
    "new_password",
    "current_password",
    "totp_secret",
    "recovery_code",
    "recovery_codes",
    "code_hash",
    "public_key_or_token_hash",
    "encryption_key",
}

SENSITIVE_KEYS = SENSITIVE_EXACT_KEYS

# Substring pattern for compound secret keys
SENSITIVE_KEY_PATTERN = re.compile(
    r"(?i)(password|secret|token|cred|totp|mfa|recovery_code|passphrase|private_key|api_key|pin|cvv)"
)

# Regex patterns for values containing sensitive patterns
JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9-_]+\.[A-Za-z0-9-_]+\.[A-Za-z0-9-_]+")
BEARER_PATTERN = re.compile(r"(?i)bearer\s+[A-Za-z0-9\-_.]+")
BANK_ACCOUNT_PATTERN = re.compile(r"\b(\d{6,})(\d{4})\b")
ETH_PHONE_PATTERN = re.compile(r"(?:\+251|\b251|\b0)[97]\d{8}\b")

NON_SENSITIVE_EXEMPTIONS = {
    "account_code",
    "currency_code",
    "idempotency_key",
    "system_code",
    "status_code",
    "error_code",
    "project_code",
    "config_key",
}


def is_sensitive_key(k: str) -> bool:
    """Check whether a dictionary key is classified as containing credentials or secrets."""
    kl = str(k).lower()
    if kl in SENSITIVE_EXACT_KEYS:
        return True
    if kl in NON_SENSITIVE_EXEMPTIONS:
        return False
    return bool(SENSITIVE_KEY_PATTERN.search(kl))


def sanitize_string_value(s: str) -> str:
    """Sanitize sensitive patterns inside string payloads."""
    # Check if string is serialized JSON
    stripped = s.strip()
    if (stripped.startswith("{") and stripped.endswith("}")) or (
        stripped.startswith("[") and stripped.endswith("]")
    ):
        try:
            parsed = json.loads(stripped)
            sanitized_parsed = _sanitize_value(parsed)
            return json.dumps(sanitized_parsed, separators=(",", ":"))
        except (json.JSONDecodeError, ValueError):
            pass

    s = JWT_PATTERN.sub("[REDACTED_JWT]", s)
    s = BEARER_PATTERN.sub("Bearer [REDACTED]", s)
    s = ETH_PHONE_PATTERN.sub("[REDACTED_PHONE]", s)
    s = BANK_ACCOUNT_PATTERN.sub(r"***\2", s)
    return s


def _sanitize_value(val: Any) -> Any:
    """Sanitize individual values, recursing through nested dicts, lists, tuples, and strings."""
    if isinstance(val, dict):
        return sanitize_audit_dict(val)
    if isinstance(val, list):
        return [_sanitize_value(item) for item in val]
    if isinstance(val, tuple):
        return tuple(_sanitize_value(item) for item in val)
    if isinstance(val, set):
        return [_sanitize_value(item) for item in val]
    if isinstance(val, str):
        return sanitize_string_value(val)
    if isinstance(val, uuid.UUID):
        return str(val)
    if isinstance(val, datetime):
        return val.isoformat()
    return val


def sanitize_audit_dict(data: dict[str, Any] | None) -> dict[str, Any] | None:
    """Recursively scrub sensitive keys and token patterns from audit dictionaries."""
    if data is None:
        return None

    sanitized: dict[str, Any] = {}
    for k, v in data.items():
        if isinstance(v, (dict, list, tuple)):
            sanitized[k] = _sanitize_value(v)
        elif is_sensitive_key(str(k)):
            sanitized[k] = "[REDACTED]"
        else:
            sanitized[k] = _sanitize_value(v)
    return sanitized


def format_canonical_timestamp(ts: datetime | str) -> str:
    """Normalize datetime representations to identical ISO strings across SQLite and PostgreSQL."""
    if isinstance(ts, str):
        s = ts.replace(" ", "T")
        if "+" in s:
            s = s.split("+")[0]
        s = s.removesuffix("Z")
        return s
    if isinstance(ts, datetime):
        if ts.tzinfo is not None:
            ts = ts.astimezone(UTC).replace(tzinfo=None)
        return ts.isoformat()
    return str(ts)


def compute_canonical_hash(
    *,
    prev_hash: str,
    seq: int,
    id_: uuid.UUID | str,
    user_id: uuid.UUID | str | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | str,
    created_at: datetime | str,
    correlation_id: str | None = None,
    business_justification: str | None = None,
    old_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
    approval_metadata: dict[str, Any] | None = None,
) -> str:
    """
    Produce deterministic SHA-256 hash for an audit log record.

    Ensures cryptographic tamper-evidence per NIST SP 800-92 / OWASP ASVS.
    """
    created_str = format_canonical_timestamp(created_at)
    canonical = {
        "action": str(action),
        "approval_metadata": approval_metadata,
        "business_justification": business_justification,
        "correlation_id": correlation_id,
        "created_at": created_str,
        "entity_id": str(entity_id),
        "entity_type": str(entity_type),
        "id": str(id_),
        "new_values": new_values,
        "old_values": old_values,
        "prev_hash": str(prev_hash),
        "seq": int(seq),
        "user_id": str(user_id) if user_id else None,
    }
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_merkle_root(hashes: list[str]) -> str:
    """
    Calculate the binary Merkle tree root hash from an ordered list of SHA-256 hashes.

    If the list is empty, returns an empty string. If odd count at any level,
    duplicates the last node to pair.
    """
    if not hashes:
        return ""
    current = list(hashes)
    while len(current) > 1:
        next_level = []
        for i in range(0, len(current), 2):
            left = current[i]
            right = current[i + 1] if i + 1 < len(current) else left
            combined = hashlib.sha256((left + right).encode("utf-8")).hexdigest()
            next_level.append(combined)
        current = next_level
    return current[0]


class AuditService:
    """
    Append-only audit event recorder with SHA-256 hash chaining and Merkle checkpoints.

    Participates in the caller's transaction without committing or rolling back.
    """

    def __init__(self) -> None:
        self._lock: asyncio.Lock | None = None
        self._state: dict[Any, tuple[int, str]] = {}

    def _get_lock(self) -> asyncio.Lock:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if (
            self._lock is None
            or (loop is not None and getattr(self._lock, "_loop", None) is not None and self._lock._loop is not loop)
        ):
            self._lock = asyncio.Lock()
        return self._lock

    async def log(
        self,
        db: AsyncSession,
        *,
        user_id: uuid.UUID | None = None,
        action: AuditAction | str,
        entity_type: str,
        entity_id: uuid.UUID,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
        ip_address: str | None = None,
        correlation_id: str | None = None,
        business_justification: str | None = None,
        approval_metadata: dict[str, Any] | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        """
        Record an immutable audit log entry within the caller's transaction.

        Guarantees sensitive fields are never written to the audit log and
        cryptographically binds the record into the SHA-256 hash chain.
        """
        action_str = action.value if isinstance(action, AuditAction) else str(action)
        clean_old = sanitize_audit_dict(old_values)
        clean_new = sanitize_audit_dict(new_values)
        clean_approval = sanitize_audit_dict(approval_metadata) if approval_metadata else None

        # Acquire before any process-local lock. The database holds this until
        # commit or rollback, including when a writer emits several events.
        postgres = db.get_bind().dialect.name == "postgresql"
        if postgres:
            await db.execute(text("SELECT pg_advisory_xact_lock(804873015)"))
        async with self._get_lock():
            # Check pending objects in db.new first to correctly chain consecutive uncommitted logs within the same session
            pending = [
                obj for obj in db.new
                if isinstance(obj, AuditLog) and obj.sequence_number is not None
            ]
            if pending:
                pending.sort(key=lambda x: x.sequence_number, reverse=True)
                next_seq = pending[0].sequence_number + 1
                prev_hash = pending[0].entry_hash or ("0" * 64)
            else:
                bind = getattr(db.get_bind(), "engine", db.get_bind())

                # Fetch last sequence number and entry_hash from database
                stmt = (
                    select(AuditLog.sequence_number, AuditLog.entry_hash)
                    .order_by(AuditLog.sequence_number.desc())
                    .limit(1)
                )
                result = await db.execute(stmt)
                last_row = result.first()

                db_seq = last_row[0] if last_row and last_row[0] is not None else 0
                db_hash = last_row[1] if last_row and last_row[1] is not None else ("0" * 64)

                cached = None if postgres else self._state.get(bind)
                if cached is not None and cached[0] >= db_seq:
                    next_seq = cached[0] + 1
                    prev_hash = cached[1]
                else:
                    next_seq = (db_seq + 1) if db_seq > 0 else 1
                    prev_hash = db_hash

            entry_id = uuid.uuid4()
            now_utc = datetime.now(UTC)
            cid = correlation_id or get_correlation_id()

            entry_hash = compute_canonical_hash(
                prev_hash=prev_hash,
                seq=next_seq,
                id_=entry_id,
                user_id=user_id,
                action=action_str,
                entity_type=entity_type,
                entity_id=entity_id,
                created_at=now_utc,
                correlation_id=cid,
                business_justification=business_justification,
                old_values=clean_old,
                new_values=clean_new,
                approval_metadata=clean_approval,
            )

            try:
                bind = getattr(db.get_bind(), "engine", db.get_bind())
                self._state[bind] = (next_seq, entry_hash)
            except Exception:  # noqa: BLE001, S110
                pass

            entry = AuditLog(
                id=entry_id,
                user_id=user_id,
                sequence_number=next_seq,
                previous_entry_hash=prev_hash,
                entry_hash=entry_hash,
                correlation_id=cid,
                business_justification=business_justification,
                approval_metadata=clean_approval,
                user_agent=user_agent,
                action=action_str,
                entity_type=entity_type,
                entity_id=entity_id,
                old_values=clean_old,
                new_values=clean_new,
                ip_address=ip_address,
                created_at=now_utc,
            )
            db.add(entry)
            return entry

    async def list_logs(
        self,
        db: AsyncSession,
        *,
        filters: dict[str, Any] | None = None,
        page: int = 1,
        per_page: int = 25,
    ) -> PaginatedResult:
        """Query audit log entries with pagination and optional filters."""
        query = select(AuditLog)
        filters = filters or {}

        if filters.get("user_id"):
            query = query.where(AuditLog.user_id == filters["user_id"])
        if filters.get("entity_type"):
            query = query.where(AuditLog.entity_type == filters["entity_type"])
        if filters.get("action"):
            action_val = (
                filters["action"].value
                if isinstance(filters["action"], AuditAction)
                else str(filters["action"])
            )
            query = query.where(AuditLog.action == action_val)
        if filters.get("entity_id"):
            query = query.where(AuditLog.entity_id == filters["entity_id"])
        if filters.get("from_date"):
            query = query.where(AuditLog.created_at >= filters["from_date"])
        if filters.get("to_date"):
            query = query.where(AuditLog.created_at <= filters["to_date"])
        if filters.get("correlation_id"):
            query = query.where(AuditLog.correlation_id == filters["correlation_id"])

        query = query.order_by(AuditLog.sequence_number.desc().nullslast(), AuditLog.created_at.desc())
        return await paginate(db, query, page=page, per_page=per_page)

    async def verify_chain(
        self,
        db: AsyncSession,
        *,
        from_seq: int | None = None,
        to_seq: int | None = None,
    ) -> dict[str, Any]:
        """
        Verify the continuous cryptographic integrity of the audit log hash chain and checkpoints.

        Checks:
            1. Monotonic sequence continuity without missing entries.
            2. Exact match between current previous_entry_hash and predecessor entry_hash.
            3. Deterministic canonical recomputation of entry_hash.
            4. Checkpoint anchors and Merkle tree roots.
        """
        query = select(AuditLog).order_by(AuditLog.sequence_number.asc())
        if from_seq is not None:
            query = query.where(AuditLog.sequence_number >= from_seq)
        if to_seq is not None:
            query = query.where(AuditLog.sequence_number <= to_seq)

        result = await db.execute(query)
        records = list(result.scalars().all())

        errors: list[str] = []
        verified_count = 0

        if not records:
            return {
                "verified": True,
                "total_records": 0,
                "verified_records": 0,
                "checkpoints_verified": 0,
                "errors": [],
            }

        prev_hash = "0" * 64
        expected_seq = records[0].sequence_number or 1

        for idx, rec in enumerate(records):
            seq = rec.sequence_number
            if seq is None:
                errors.append(f"Record id={rec.id} has NULL sequence_number")
                continue

            # Check sequence continuity
            if idx == 0 and from_seq is None:
                if seq != 1:
                    errors.append(f"Genesis record sequence_number is {seq}, expected 1")
            elif idx > 0 and seq != expected_seq:
                errors.append(f"Sequence break: expected {expected_seq}, found {seq}")

            # Check previous entry hash linkage
            if idx == 0 and from_seq is None:
                if rec.previous_entry_hash and rec.previous_entry_hash != ("0" * 64):
                    errors.append(
                        f"Genesis record previous_entry_hash mismatch: expected {'0'*64}, found {rec.previous_entry_hash}"
                    )
            elif idx > 0 and rec.previous_entry_hash != prev_hash:
                errors.append(
                    f"Hash chain break at seq {seq}: previous_entry_hash {rec.previous_entry_hash} != predecessor entry_hash {prev_hash}"
                )

            # Recompute canonical hash
            recomputed = compute_canonical_hash(
                prev_hash=rec.previous_entry_hash or ("0" * 64),
                seq=seq,
                id_=rec.id,
                user_id=rec.user_id,
                action=rec.action,
                entity_type=rec.entity_type,
                entity_id=rec.entity_id,
                created_at=rec.created_at,
                correlation_id=rec.correlation_id,
                business_justification=rec.business_justification,
                old_values=rec.old_values,
                new_values=rec.new_values,
                approval_metadata=rec.approval_metadata,
            )

            if rec.entry_hash != recomputed:
                errors.append(
                    f"Tamper detected at seq {seq}: stored hash {rec.entry_hash} != calculated hash {recomputed}"
                )
            else:
                verified_count += 1

            prev_hash = rec.entry_hash
            expected_seq = seq + 1

        # Verify checkpoints
        cp_query = select(AuditCheckpoint).order_by(AuditCheckpoint.start_sequence_number.asc())
        if from_seq is not None:
            cp_query = cp_query.where(AuditCheckpoint.end_sequence_number >= from_seq)
        if to_seq is not None:
            cp_query = cp_query.where(AuditCheckpoint.start_sequence_number <= to_seq)

        cp_result = await db.execute(cp_query)
        checkpoints = list(cp_result.scalars().all())
        verified_checkpoints = 0

        # Build mapping from seq to record entry_hash
        seq_to_hash = {r.sequence_number: r.entry_hash for r in records if r.sequence_number is not None}

        for cp in checkpoints:
            range_hashes = [
                seq_to_hash[s]
                for s in range(cp.start_sequence_number, cp.end_sequence_number + 1)
                if s in seq_to_hash
            ]
            if len(range_hashes) == cp.record_count:
                computed_root = compute_merkle_root(range_hashes)
                if computed_root != cp.merkle_root_hash:
                    errors.append(
                        f"Checkpoint {cp.id} Merkle root mismatch: expected {cp.merkle_root_hash}, computed {computed_root}"
                    )
                elif range_hashes[-1] != cp.chain_head_hash:
                    errors.append(
                        f"Checkpoint {cp.id} chain head mismatch: expected {cp.chain_head_hash}, found {range_hashes[-1]}"
                    )
                else:
                    verified_checkpoints += 1

        return {
            "verified": len(errors) == 0,
            "total_records": len(records),
            "verified_records": verified_count,
            "checkpoints_verified": verified_checkpoints,
            "errors": errors,
        }

    async def create_checkpoint(
        self,
        db: AsyncSession,
        *,
        user_id: uuid.UUID | None = None,
    ) -> AuditCheckpoint:
        """
        Anchor current audit log head into a signed Merkle checkpoint.

        Computes Merkle root over newly created audit records and persists AuditCheckpoint.
        """
        # Find latest checkpoint
        cp_stmt = select(AuditCheckpoint).order_by(AuditCheckpoint.end_sequence_number.desc()).limit(1)
        cp_res = await db.execute(cp_stmt)
        latest_cp = cp_res.scalars().first()

        start_seq = (latest_cp.end_sequence_number + 1) if latest_cp else 1

        # Fetch records from start_seq
        log_stmt = (
            select(AuditLog)
            .where(AuditLog.sequence_number >= start_seq)
            .order_by(AuditLog.sequence_number.asc())
        )
        log_res = await db.execute(log_stmt)
        records = list(log_res.scalars().all())

        if not records:
            raise BusinessValidationError("No new audit log records available to checkpoint.")

        end_seq = records[-1].sequence_number or start_seq
        record_count = len(records)
        chain_head_hash = records[-1].entry_hash
        merkle_root = compute_merkle_root([r.entry_hash for r in records])

        checkpoint = AuditCheckpoint(
            start_sequence_number=start_seq,
            end_sequence_number=end_seq,
            record_count=record_count,
            chain_head_hash=chain_head_hash,
            merkle_root_hash=merkle_root,
        )
        db.add(checkpoint)
        await db.flush()

        # Emit audit log for the checkpoint
        await self.log(
            db,
            user_id=user_id,
            action=AuditAction.CHECKPOINT,
            entity_type="audit_checkpoint",
            entity_id=checkpoint.id,
            new_values={
                "start_seq": start_seq,
                "end_seq": end_seq,
                "record_count": record_count,
                "merkle_root": merkle_root,
            },
            business_justification="Cryptographic audit trail anchoring checkpoint",
        )

        return checkpoint

    async def list_checkpoints(
        self,
        db: AsyncSession,
        page: int = 1,
        per_page: int = 25,
    ) -> PaginatedResult:
        """List audit checkpoints ordered by timestamp descending."""
        query = select(AuditCheckpoint).order_by(AuditCheckpoint.checkpoint_timestamp.desc())
        return await paginate(db, query, page=page, per_page=per_page)


audit_service = AuditService()
verify_audit_log_integrity = audit_service.verify_chain


async def log_audit_event(
    db: AsyncSession,
    user_id: uuid.UUID | None = None,
    action: AuditAction | str = AuditAction.CREATE,
    entity_type: str = "UNKNOWN",
    entity_id: uuid.UUID | None = None,
    old_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    ip_address: str | None = None,
    business_justification: str | None = None,
    correlation_id: str | None = None,
) -> AuditLog:
    """Convenience wrapper delegating to audit_service.log."""
    return await audit_service.log(
        db,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id or uuid.uuid4(),
        old_values=old_values,
        new_values=new_values or after_state,
        ip_address=ip_address,
        business_justification=business_justification,
        correlation_id=correlation_id,
    )

