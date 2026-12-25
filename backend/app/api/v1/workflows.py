"""Workflow CRUD, versioning, and execution API routes."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.enums import ExecutionStatus, UserRole, WorkflowStatus
from app.models.execution import WorkflowExecution
from app.models.user import User
from app.models.workflow import Workflow, WorkflowVersion
from app.schemas.auth import MessageResponse
from app.schemas.workflow import (
    ExecuteWorkflowRequest,
    WorkflowCreateRequest,
    WorkflowExecutionResponse,
    WorkflowResponse,
    WorkflowUpdateRequest,
)
from app.services.workflow_engine import execute_workflow_run
from app.tasks.workflow_tasks import execute_workflow_task

workflows_router = APIRouter(prefix="/workflows", tags=["Workflows"])
executions_router = APIRouter(prefix="/executions", tags=["Executions"])


def _can_access_workflow(user: User, workflow: Workflow) -> bool:
    if user.role in (UserRole.ADMIN, UserRole.MANAGER):
        return True
    return workflow.owner_id == user.id


def _get_workflow_or_404(db: Session, workflow_id: UUID) -> Workflow:
    workflow = (
        db.query(Workflow)
        .filter(Workflow.id == workflow_id, Workflow.is_archived.is_(False))
        .first()
    )
    if workflow is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")
    return workflow


def _serialize_workflow(db: Session, workflow: Workflow) -> WorkflowResponse:
    latest_ver = (
        db.query(WorkflowVersion)
        .filter(
            WorkflowVersion.workflow_id == workflow.id,
            WorkflowVersion.version_number == workflow.current_version,
        )
        .first()
    )
    resp = WorkflowResponse.model_validate(workflow)
    resp.latest_definition = latest_ver.definition if latest_ver else None
    return resp


@workflows_router.post(
    "",
    response_model=WorkflowResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new workflow with initial version",
)
def create_workflow(
    payload: WorkflowCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowResponse:
    workflow = Workflow(
        name=payload.name.strip(),
        description=payload.description,
        status=WorkflowStatus.DRAFT,
        owner_id=current_user.id,
        current_version=1,
        is_archived=False,
    )
    db.add(workflow)
    db.flush()

    version = WorkflowVersion(
        workflow_id=workflow.id,
        version_number=1,
        definition=payload.definition.model_dump(),
        change_summary=payload.change_summary or "Initial version",
        created_by_id=current_user.id,
    )
    db.add(version)
    db.commit()
    db.refresh(workflow)
    return _serialize_workflow(db, workflow)


@workflows_router.get(
    "",
    response_model=list[WorkflowResponse],
    summary="List workflows accessible to the current user",
)
def list_workflows(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[WorkflowResponse]:
    query = db.query(Workflow).filter(Workflow.is_archived.is_(False))
    if current_user.role == UserRole.EMPLOYEE:
        query = query.filter(Workflow.owner_id == current_user.id)

    workflows = query.order_by(Workflow.created_at.desc()).offset(skip).limit(limit).all()
    return [_serialize_workflow(db, wf) for wf in workflows]


@workflows_router.get(
    "/{workflow_id}",
    response_model=WorkflowResponse,
    summary="Get workflow details by ID",
)
def get_workflow(
    workflow_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowResponse:
    workflow = _get_workflow_or_404(db, workflow_id)
    if not _can_access_workflow(current_user, workflow):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to access this workflow",
        )
    return _serialize_workflow(db, workflow)


@workflows_router.patch(
    "/{workflow_id}",
    response_model=WorkflowResponse,
    summary="Update workflow metadata and/or create a new version",
)
def update_workflow(
    workflow_id: UUID,
    payload: WorkflowUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowResponse:
    workflow = _get_workflow_or_404(db, workflow_id)
    if not _can_access_workflow(current_user, workflow):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to update this workflow",
        )

    if payload.name is not None:
        workflow.name = payload.name.strip()
    if payload.description is not None:
        workflow.description = payload.description

    if payload.definition is not None:
        next_version = workflow.current_version + 1
        version = WorkflowVersion(
            workflow_id=workflow.id,
            version_number=next_version,
            definition=payload.definition.model_dump(),
            change_summary=payload.change_summary or f"Updated to version {next_version}",
            created_by_id=current_user.id,
        )
        db.add(version)
        workflow.current_version = next_version

    db.commit()
    db.refresh(workflow)
    return _serialize_workflow(db, workflow)


@workflows_router.delete(
    "/{workflow_id}",
    response_model=MessageResponse,
    summary="Delete a workflow",
)
def delete_workflow(
    workflow_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    workflow = _get_workflow_or_404(db, workflow_id)
    if not _can_access_workflow(current_user, workflow):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to delete this workflow",
        )

    db.delete(workflow)
    db.commit()
    return MessageResponse(message="Workflow deleted successfully")


@workflows_router.post(
    "/{workflow_id}/activate",
    response_model=WorkflowResponse,
    summary="Activate a workflow",
)
def activate_workflow(
    workflow_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowResponse:
    workflow = _get_workflow_or_404(db, workflow_id)
    if not _can_access_workflow(current_user, workflow):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to activate this workflow",
        )
    workflow.status = WorkflowStatus.ACTIVE
    db.commit()
    db.refresh(workflow)
    return _serialize_workflow(db, workflow)


@workflows_router.post(
    "/{workflow_id}/deactivate",
    response_model=WorkflowResponse,
    summary="Deactivate (pause) a workflow",
)
def deactivate_workflow(
    workflow_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowResponse:
    workflow = _get_workflow_or_404(db, workflow_id)
    if not _can_access_workflow(current_user, workflow):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to deactivate this workflow",
        )
    workflow.status = WorkflowStatus.PAUSED
    db.commit()
    db.refresh(workflow)
    return _serialize_workflow(db, workflow)


@workflows_router.post(
    "/{workflow_id}/execute",
    response_model=WorkflowExecutionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Execute an active workflow (supports idempotency key and Celery async)",
)
def execute_workflow(
    workflow_id: UUID,
    payload: ExecuteWorkflowRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowExecution:
    workflow = _get_workflow_or_404(db, workflow_id)
    if not _can_access_workflow(current_user, workflow):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to execute this workflow",
        )

    if workflow.status != WorkflowStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only ACTIVE workflows can be executed",
        )

    if payload.idempotency_key:
        existing_exec = (
            db.query(WorkflowExecution)
            .options(selectinload(WorkflowExecution.steps))
            .filter(WorkflowExecution.idempotency_key == payload.idempotency_key)
            .first()
        )
        if existing_exec is not None:
            return existing_exec

    latest_version = (
        db.query(WorkflowVersion)
        .filter(
            WorkflowVersion.workflow_id == workflow.id,
            WorkflowVersion.version_number == workflow.current_version,
        )
        .first()
    )

    execution = WorkflowExecution(
        workflow_id=workflow.id,
        workflow_version_id=latest_version.id if latest_version else None,
        triggered_by_id=current_user.id,
        status=ExecutionStatus.PENDING,
        idempotency_key=payload.idempotency_key,
        trigger_payload=payload.trigger_payload,
    )
    db.add(execution)
    db.commit()
    db.refresh(execution)

    if payload.run_async:
        execute_workflow_task.delay(str(execution.id))
        return (
            db.query(WorkflowExecution)
            .options(selectinload(WorkflowExecution.steps))
            .filter(WorkflowExecution.id == execution.id)
            .first()
        )

    execute_workflow_run(db, execution)
    return (
        db.query(WorkflowExecution)
        .options(selectinload(WorkflowExecution.steps))
        .filter(WorkflowExecution.id == execution.id)
        .first()
    )


@workflows_router.get(
    "/{workflow_id}/executions",
    response_model=list[WorkflowExecutionResponse],
    summary="List executions for a workflow",
)
def list_workflow_executions(
    workflow_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[WorkflowExecution]:
    workflow = _get_workflow_or_404(db, workflow_id)
    if not _can_access_workflow(current_user, workflow):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to view executions for this workflow",
        )

    return (
        db.query(WorkflowExecution)
        .options(selectinload(WorkflowExecution.steps))
        .filter(WorkflowExecution.workflow_id == workflow.id)
        .order_by(WorkflowExecution.created_at.desc())
        .all()
    )


@executions_router.get(
    "/{execution_id}",
    response_model=WorkflowExecutionResponse,
    summary="Get execution details and steps by execution ID",
)
def get_execution(
    execution_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowExecution:
    execution = (
        db.query(WorkflowExecution)
        .options(selectinload(WorkflowExecution.steps))
        .filter(WorkflowExecution.id == execution_id)
        .first()
    )
    if execution is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found")

    workflow = db.query(Workflow).filter(Workflow.id == execution.workflow_id).first()
    if workflow is None or not _can_access_workflow(current_user, workflow):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to access this execution",
        )
    return execution
