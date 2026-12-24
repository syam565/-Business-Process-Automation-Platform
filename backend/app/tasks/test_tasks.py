import logging
from datetime import datetime, timezone

from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="autoops.ping", bind=True)
def ping_task(self, message: str = "pong") -> dict:
    """Basic Celery connectivity and execution test task."""
    logger.info("Executing ping_task", extra={"task_id": self.request.id})
    return {
        "status": "ok",
        "message": message,
        "task_id": self.request.id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
