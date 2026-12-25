"""Pydantic v2 schemas for Audit Logs and integrity verification."""
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_id: UUID | None = None
    action: str
    entity_type: str
    entity_id: str | None = None
    details: dict[str, Any]
    previous_hash: str | None = None
    record_hash: str
    created_at: datetime


class AuditVerifyResponse(BaseModel):
    valid: bool
    checked: int
    broken_at_index: int | None = None
    broken_record_id: str | None = None
    reason: str | None = None
