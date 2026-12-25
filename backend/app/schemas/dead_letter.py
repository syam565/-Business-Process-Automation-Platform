"""Pydantic v2 schemas for Dead-Letter Tasks."""
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import DeadLetterStatus


class DeadLetterTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_name: str
    celery_task_id: str | None = None
    execution_id: UUID | None = None
    payload: dict[str, Any]
    error_message: str
    retry_count: int
    status: DeadLetterStatus
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
