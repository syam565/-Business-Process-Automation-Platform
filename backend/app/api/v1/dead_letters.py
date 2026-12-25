"""Dead-Letter Queue management REST APIs (ADMIN only)."""
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.dead_letter import DeadLetterTask
from app.models.enums import DeadLetterStatus, UserRole
from app.models.user import User
from app.schemas.dead_letter import DeadLetterTaskResponse
from app.services.audit_service import record_audit_event
from app.tasks.workflow_tasks import execute_workflow_task

router = APIRouter(prefix="/dead-letters", tags=["Dead Letter Queue"])


def _get_or_404(db: Session, task_id: UUID) -> DeadLetterTask:
    item = db.query(DeadLetterTask).filter(DeadLetterTask.id == task_id).first()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dead-letter task not found")
    return item


@router.get(
    "",
    response_model=list[DeadLetterTaskResponse],
    summary="List dead-letter tasks (ADMIN only)",
)
def list_dead_letters(
    status_filter: DeadLetterStatus | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[DeadLetterTask]:
    query = db.query(DeadLetterTask)
    if status_filter is not None:
        query = query.filter(DeadLetterTask.status == status_filter)
    return query.order_by(DeadLetterTask.created_at.desc()).offset(skip).limit(limit).all()


@router.get(
    "/{task_id}",
    response_model=DeadLetterTaskResponse,
    summary="Inspect a dead-letter task by ID (ADMIN only)",
)
def get_dead_letter(
    task_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN)),
) -> DeadLetterTask:
    return _get_or_404(db, task_id)


@router.post(
    "/{task_id}/retry",
    response_model=DeadLetterTaskResponse,
    summary="Retry a dead-letter task (ADMIN only)",
)
def retry_dead_letter(
    task_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> DeadLetterTask:
    item = _get_or_404(db, task_id)
    if item.status != DeadLetterStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Dead-letter task cannot be retried in status {item.status.value}",
        )

    item.status = DeadLetterStatus.RETRYING
    item.retry_count += 1
    item.resolved_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        action="dead_letter.retried",
        entity_type="dead_letter_task",
        entity_id=str(item.id),
        actor_id=current_user.id,
        details={"task_name": item.task_name, "retry_count": item.retry_count},
    )
    db.commit()
    db.refresh(item)

    if item.execution_id:
        execute_workflow_task.delay(str(item.execution_id))

    return item


@router.post(
    "/{task_id}/discard",
    response_model=DeadLetterTaskResponse,
    summary="Discard a dead-letter task (ADMIN only)",
)
def discard_dead_letter(
    task_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> DeadLetterTask:
    item = _get_or_404(db, task_id)
    if item.status != DeadLetterStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Dead-letter task cannot be discarded in status {item.status.value}",
        )

    item.status = DeadLetterStatus.DISCARDED
    item.resolved_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        action="dead_letter.discarded",
        entity_type="dead_letter_task",
        entity_id=str(item.id),
        actor_id=current_user.id,
        details={"task_name": item.task_name},
    )
    db.commit()
    db.refresh(item)
    return item
