"""Pydantic v2 schemas for workflows, rules, conditions, actions, and executions."""
from datetime import datetime
from typing import Any, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ExecutionStatus, StepStatus, WorkflowStatus

ConditionOperator = Literal[
    "equals",
    "not_equals",
    "greater_than",
    "less_than",
    "greater_than_or_equal",
    "less_than_or_equal",
    "contains",
    "not_contains",
    "exists",
    "not_exists",
]


class ConditionRule(BaseModel):
    """Single leaf condition evaluated against execution context."""

    field: str = Field(min_length=1, max_length=255)
    operator: ConditionOperator
    value: Any = None


class ConditionGroup(BaseModel):
    """Nested logical AND/OR group of conditions."""

    logic: Literal["AND", "OR"] = "AND"
    rules: list[Union["ConditionRule", "ConditionGroup"]] = Field(min_length=1)


ConditionGroup.model_rebuild()


class WorkflowAction(BaseModel):
    """Single automated action step inside a workflow definition."""

    key: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=255)
    type: Literal[
        "set_variable",
        "log",
        "transform",
        "webhook",
        "email",
        "connector",
        "approval",
        "condition_branch",
        "fail",
    ]
    config: dict[str, Any] = Field(default_factory=dict)
    condition: ConditionGroup | ConditionRule | None = None
    then_actions: list["WorkflowAction"] = Field(default_factory=list)
    else_actions: list["WorkflowAction"] = Field(default_factory=list)


WorkflowAction.model_rebuild()


class TriggerConfig(BaseModel):
    type: Literal["manual", "webhook", "schedule", "event"] = "manual"
    config: dict[str, Any] = Field(default_factory=dict)


class WorkflowDefinition(BaseModel):
    trigger: TriggerConfig = Field(default_factory=TriggerConfig)
    conditions: ConditionGroup | None = None
    actions: list[WorkflowAction] = Field(default_factory=list)


class WorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    definition: WorkflowDefinition = Field(default_factory=WorkflowDefinition)
    change_summary: str | None = Field(default="Initial version", max_length=500)


class WorkflowUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    definition: WorkflowDefinition | None = None
    change_summary: str | None = Field(default=None, max_length=500)


class WorkflowVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workflow_id: UUID
    version_number: int
    definition: dict[str, Any]
    change_summary: str | None = None
    created_by_id: UUID
    created_at: datetime


class WorkflowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None = None
    status: WorkflowStatus
    owner_id: UUID
    current_version: int
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    latest_definition: dict[str, Any] | None = None


class ExecuteWorkflowRequest(BaseModel):
    trigger_payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
    run_async: bool = False


class ExecutionStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    execution_id: UUID
    step_key: str
    step_name: str
    step_type: str
    step_order: int
    status: StepStatus
    retry_count: int
    input_data: dict[str, Any] | None = None
    output_data: dict[str, Any] | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class WorkflowExecutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workflow_id: UUID
    workflow_version_id: UUID | None = None
    triggered_by_id: UUID | None = None
    status: ExecutionStatus
    idempotency_key: str | None = None
    trigger_payload: dict[str, Any]
    result_payload: dict[str, Any] | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
    steps: list[ExecutionStepResponse] = Field(default_factory=list)
