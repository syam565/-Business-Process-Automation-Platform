"""Retry calculation (exponential backoff) and dead-letter queue service."""
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.dead_letter import DeadLetterTask
from app.models.enums import DeadLetterStatus
from app.services.audit_service import record_audit_event


def compute_backoff_seconds(
    attempt: int,
    base_delay: float = 2.0,
    max_delay: float = 300.0,
) -> float:
    """Compute exponential backoff delay capped at max_delay."""
    if attempt < 0:
        attempt = 0
    return min(base_delay * (2 ** attempt), max_delay)


def record_dead_letter(
    db: Session,
    task_name: str,
    error_message: str,
    payload: dict[str, Any] | None = None,
    celery_task_id: str | None = None,
    execution_id: UUID | None = None,
    retry_count: int = 0,
    actor_id: UUID | None = None,
) -> DeadLetterTask:
    """Persist a permanently failed task into the dead-letter queue."""
    # Prevent duplicate open dead-letter rows for the same celery_task_id
    if celery_task_id:
        existing = (
            db.query(DeadLetterTask)
            .filter(
                DeadLetterTask.celery_task_id == celery_task_id,
                DeadLetterTask.status == DeadLetterStatus.OPEN,
            )
            .first()
        )
        if existing is not None:
            return existing

    entry = DeadLetterTask(
        task_name=task_name,
        celery_task_id=celery_task_id,
        execution_id=execution_id,
        payload=payload or {},
        error_message=error_message[:4000],
        retry_count=retry_count,
        status=DeadLetterStatus.OPEN,
    )
    db.add(entry)
    db.flush()

    record_audit_event(
        db,
        action="task.dead_lettered",
        entity_type="dead_letter_task",
        entity_id=str(entry.id),
        actor_id=actor_id,
        details={
            "task_name": task_name,
            "execution_id": str(execution_id) if execution_id else None,
            "retry_count": retry_count,
        },
    )
    db.commit()
    db.refresh(entry)
    return entry
