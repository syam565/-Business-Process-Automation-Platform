"""Celery background tasks for workflow execution."""
import logging
from uuid import UUID

from app.db.session import SessionLocal
from app.models.execution import WorkflowExecution
from app.services.workflow_engine import execute_workflow_run
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="autoops.execute_workflow", bind=True)
def execute_workflow_task(self, execution_id: str) -> dict:
    """Execute a persisted WorkflowExecution in the background via Celery."""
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
    finally:
        db.close()
