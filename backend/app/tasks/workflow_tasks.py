"""Celery background tasks for workflow execution with exponential backoff & DLQ."""
import logging
from uuid import UUID

from app.db.session import SessionLocal
from app.models.execution import WorkflowExecution
from app.services.audit_service import record_audit_event
from app.services.dead_letter_service import compute_backoff_seconds, record_dead_letter
from app.services.workflow_engine import execute_workflow_run
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)
MAX_RETRIES = 3


@celery_app.task(name="autoops.execute_workflow", bind=True, max_retries=MAX_RETRIES)
def execute_workflow_task(self, execution_id: str) -> dict:
    """Execute a persisted WorkflowExecution with exponential backoff retries and DLQ."""
    db = SessionLocal()
    try:
        execution = (
            db.query(WorkflowExecution)
            .filter(WorkflowExecution.id == UUID(execution_id))
            .first()
        )
        if execution is None:
            logger.error("WorkflowExecution %s not found", execution_id)
            return {"status": "error", "detail": "execution not found"}

        result = execute_workflow_run(db, execution)
        return {
            "status": result.status.value,
            "execution_id": str(result.id),
            "task_id": self.request.id,
        }
    except Exception as exc:
        retry_num = int(getattr(self.request, "retries", 0))
        if retry_num < MAX_RETRIES:
            delay = compute_backoff_seconds(retry_num)
            record_audit_event(
                db,
                action="task.retry",
                entity_type="workflow_execution",
                entity_id=execution_id,
                details={"retry": retry_num + 1, "delay_seconds": delay, "error": str(exc)},
            )
            db.commit()
            raise self.retry(exc=exc, countdown=delay)

        record_dead_letter(
            db,
            task_name=self.name,
            error_message=str(exc),
            payload={"execution_id": execution_id},
            celery_task_id=self.request.id,
            execution_id=UUID(execution_id),
            retry_count=retry_num,
        )
        return {"status": "dead_lettered", "execution_id": execution_id}
    finally:
        db.close()
