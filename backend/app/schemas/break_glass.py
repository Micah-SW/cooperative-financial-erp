"""
Break-Glass Emergency Recovery Pydantic Schemas.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class BreakGlassInitiateRequest(BaseModel):
    target_user_identifier: str
    initiator_name: str
    initiator_email: str
    reason: str


class BreakGlassIncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_number: str
    target_user_id: uuid.UUID | None = None
    initiator_name: str
    initiator_email: str
    reason: str
    status: str
    approvals_required: int
    expires_at: datetime
    approved_at: datetime | None = None
    executed_at: datetime | None = None
    created_at: datetime


class BreakGlassApproveRequest(BaseModel):
    trustee_identifier: str
    passphrase: str
    notes: str | None = None


class BreakGlassApproveResponse(BaseModel):
    incident_number: str
    status: str
    approvals_recorded: int
    approvals_required: int
    is_quorum_met: bool
    emergency_token: str | None = None
    message: str


class BreakGlassExecuteRequest(BaseModel):
    emergency_token: str
    new_password: str


class TrusteeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    role_title: str
    email: str
    is_active: bool
