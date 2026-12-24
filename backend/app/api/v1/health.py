import logging
from datetime import datetime, timezone

import redis
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["Health"])


@router.get("", summary="Application health check")
def health_check() -> dict:
    """Return overall API liveness status."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/database", summary="PostgreSQL database health check")
def database_health_check(db: Session = Depends(get_db)) -> JSONResponse:
    """Execute a lightweight query to verify PostgreSQL connectivity."""
    try:
        db.execute(text("SELECT 1"))
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={"status": "ok", "database": "connected"},
        )
    except Exception as exc:
        logger.exception("Database health check failed")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "database": "disconnected", "detail": str(exc)},
        )


@router.get("/redis", summary="Redis broker health check")
def redis_health_check() -> JSONResponse:
    """Ping Redis to verify broker connectivity."""
    settings = get_settings()
    try:
        client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        client.ping()
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={"status": "ok", "redis": "connected"},
        )
    except Exception as exc:
        logger.exception("Redis health check failed")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "redis": "disconnected", "detail": str(exc)},
        )
