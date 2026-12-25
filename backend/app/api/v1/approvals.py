"""Human-in-the-loop Approval API routes."""
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.approval import Approval
from app.models.enums import ApprovalStatus, ExecutionStatus, StepStatus, UserRole
from app.models.execution import ExecutionStep, WorkflowExecution
from app.models.user import User
from app.schemas.approval import ApprovalDecisionRequest, ApprovalResponse
from app.services.workflow_engine import execute_workflow_run

router = APIRouter(prefix="/approvals", tags=["Approvals"])


def _get_approval_or_404(db: Session, approval_id: UUID) -> Approval:
    approval = db.query(Approval).filter(Approval.id == approval_id).first()
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    return approval


@router.get(
    "",
    response_model=list[ApprovalResponse],
    summary="List approval requests (ADMIN/MANAGER see all; EMPLOYEE sees own)",
)
def list_approvals(
    status_filter: ApprovalStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Approval]:
    query = db.query(Approval)
    if current_user.role == UserRole.EMPLOYEE:
        query = query.filter(Approval.requested_by_id == current_user.id)
    if status_filter is not None:
        query = query.filter(Approval.status == status_filter)
    return query.order_by(Approval.created_at.desc()).all()


@router.get(
    "/{approval_id}",
    response_model=ApprovalResponse,
    summary="Get approval request details",
)
def get_approval(
    approval_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Approval:
    approval = _get_approval_or_404(db, approval_id)
    if (
        current_user.role == UserRole.EMPLOYEE
        and approval.requested_by_id != current_user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to view this approval",
        )
    return approval


@router.post(
    "/{approval_id}/approve",
    response_model=ApprovalResponse,
    summary="Approve a pending request and resume workflow execution (ADMIN/MANAGER)",
)
def approve_request(
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
) -> Approval:
    approval = _get_approval_or_404(db, approval_id)
    if approval.status != ApprovalStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval has already been decided ({approval.status.value})",
        )

    now = datetime.now(timezone.utc)
    approval.status = ApprovalStatus.APPROVED
    approval.decided_by_id = current_user.id
    approval.decision_comment = payload.comment
    approval.decided_at = now

    if approval.step_id:
        step = db.query(ExecutionStep).filter(ExecutionStep.id == approval.step_id).first()
        if step is not None:
            step.status = StepStatus.COMPLETED
            step.finished_at = now
            step.output_data = {**(step.output_data or {}), "decision": "APPROVED", "comment": payload.comment}

    execution = db.query(WorkflowExecution).filter(WorkflowExecution.id == approval.execution_id).first()
    db.commit()
    db.refresh(approval)

    # Resume remaining workflow actions if paused on this approval
    if execution is not None and execution.status == ExecutionStatus.WAITING_APPROVAL:
        resume_from = (execution.result_payload or {}).get("resume_index")
        if resume_from is not None:
            execute_workflow_run(db, execution, start_index=int(resume_from))
        else:
            execution.status = ExecutionStatus.COMPLETED
            execution.finished_at = datetime.now(timezone.utc)
            db.commit()

    return approval


@router.post(
    "/{approval_id}/reject",
    response_model=ApprovalResponse,
    summary="Reject a pending request and fail the workflow execution (ADMIN/MANAGER)",
)
def reject_request(
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
) -> Approval:
    approval = _get_approval_or_404(db, approval_id)
    if approval.status != ApprovalStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval has already been decided ({approval.status.value})",
        )

    now = datetime.now(timezone.utc)
    approval.status = ApprovalStatus.REJECTED
    approval.decided_by_id = current_user.id
    approval.decision_comment = payload.comment
    approval.decided_at = now

    if approval.step_id:
        step = db.query(ExecutionStep).filter(ExecutionStep.id == approval.step_id).first()
        if step is not None:
            step.status = StepStatus.FAILED
            step.error_message = payload.comment or "Approval rejected"
            step.finished_at = now

    execution = db.query(WorkflowExecution).filter(WorkflowExecution.id == approval.execution_id).first()
    if execution is not None and execution.status == ExecutionStatus.WAITING_APPROVAL:
        execution.status = ExecutionStatus.FAILED
        execution.error_message = f"Approval rejected: {payload.comment or 'No comment provided'}"
        execution.finished_at = now

    db.commit()
    db.refresh(approval)
    return approval
