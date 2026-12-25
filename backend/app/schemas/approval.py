"""Pydantic v2 schemas for human-in-the-loop Approvals."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ApprovalStatus


class ApprovalDecisionRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=2000)


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    execution_id: UUID
    step_id: UUID | None = None
    requested_by_id: UUID | None = None
    assigned_to_id: UUID | None = None
    decided_by_id: UUID | None = None
    status: ApprovalStatus
    decision_comment: str | None = None
    decided_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
