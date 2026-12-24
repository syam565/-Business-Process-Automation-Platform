from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.db.session import get_db
from app.main import app
from app.tasks.celery_app import celery_app
from app.tasks.test_tasks import ping_task

client = TestClient(app)


def test_app_health_endpoint():
    """Verify FastAPI startup and GET /api/v1/health."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "AutoOps Studio"
    assert "timestamp" in data


def test_database_health_connected():
    """Verify GET /api/v1/health/database returns 200 when DB responds."""
    mock_db = MagicMock()
    mock_db.execute.return_value = 1

    def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db
    try:
        response = client.get("/api/v1/health/database")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "database": "connected"}
        mock_db.execute.assert_called_once()
    finally:
        app.dependency_overrides.clear()


def test_database_health_disconnected():
    """Verify GET /api/v1/health/database returns 503 on DB error."""
    mock_db = MagicMock()
    mock_db.execute.side_effect = RuntimeError("connection refused")

    def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db
    try:
        response = client.get("/api/v1/health/database")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "error"
        assert data["database"] == "disconnected"
    finally:
        app.dependency_overrides.clear()


def test_redis_health_connected():
    """Verify GET /api/v1/health/redis returns 200 when Redis responds."""
    mock_redis = MagicMock()
    mock_redis.ping.return_value = True

    with patch("app.api.v1.health.redis.Redis.from_url", return_value=mock_redis):
        response = client.get("/api/v1/health/redis")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "redis": "connected"}


def test_redis_health_disconnected():
    """Verify GET /api/v1/health/redis returns 503 on Redis error."""
    mock_redis = MagicMock()
    mock_redis.ping.side_effect = ConnectionError("redis unreachable")

    with patch("app.api.v1.health.redis.Redis.from_url", return_value=mock_redis):
        response = client.get("/api/v1/health/redis")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "error"
        assert data["redis"] == "disconnected"


def test_config_validation():
    """Verify Pydantic settings validation rejects invalid values."""
    with pytest.raises(ValidationError):
        Settings(API_V1_PREFIX="api/v1")

    with pytest.raises(ValidationError):
        Settings(ACCESS_TOKEN_EXPIRE_MINUTES=0)

    valid = Settings(
        API_V1_PREFIX="/api/v1/",
        ALLOWED_ORIGINS="http://localhost:5173, http://localhost:3000",
    )
    assert valid.API_V1_PREFIX == "/api/v1"
    assert valid.cors_origins == ["http://localhost:5173", "http://localhost:3000"]


def test_celery_ping_task_eager():
    """Verify Celery ping_task executes cleanly in eager mode."""
    prev_eager = celery_app.conf.task_always_eager
    celery_app.conf.task_always_eager = True
    try:
        result = ping_task.apply(args=["hello-autoops"])
        payload = result.get()
        assert payload["status"] == "ok"
        assert payload["message"] == "hello-autoops"
        assert "timestamp" in payload
    finally:
        celery_app.conf.task_always_eager = prev_eager
