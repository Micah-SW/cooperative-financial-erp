"""
Audit Log and Checkpoint Pydantic Schemas.

Module: Core
See: docs/archive/specifications/domain-model.md → AuditLog
"""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AuditLogResponse(BaseModel):
    """Audit log entry representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None = None
    sequence_number: int | None = None
    previous_entry_hash: str | None = None
    entry_hash: str = ""
    correlation_id: str | None = None
    business_justification: str | None = None
    approval_metadata: dict[str, Any] | None = None
    user_agent: str | None = None
    action: str
    entity_type: str
    entity_id: uuid.UUID
    old_values: dict[str, Any] | None = None
    new_values: dict[str, Any] | None = None
    ip_address: str | None = None
    created_at: datetime


class AuditCheckpointResponse(BaseModel):
    """Cryptographic Merkle checkpoint representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    checkpoint_timestamp: datetime
    start_sequence_number: int
    end_sequence_number: int
    record_count: int
    chain_head_hash: str
    merkle_root_hash: str
    signature: str | None = None
    created_at: datetime


class AuditVerificationResponse(BaseModel):
    """Cryptographic chain and checkpoint verification result."""

    verified: bool
    total_records: int
    verified_records: int
    checkpoints_verified: int
    errors: list[str]
