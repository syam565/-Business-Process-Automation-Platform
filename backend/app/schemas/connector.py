"""Pydantic v2 schemas for Connector CRUD and testing."""
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ConnectorType


class ConnectorCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    connector_type: ConnectorType
    description: str | None = Field(default=None, max_length=2000)
    config: dict[str, Any] = Field(default_factory=dict)


class ConnectorUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    config: dict[str, Any] | None = None
    is_active: bool | None = None


class ConnectorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    connector_type: ConnectorType
    description: str | None = None
    config: dict[str, Any]
    is_active: bool
    created_by_id: UUID | None = None
    created_at: datetime
    updated_at: datetime


class ConnectorTestResponse(BaseModel):
    status: str
    connector_id: UUID
    details: dict[str, Any]
