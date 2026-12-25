"""Phase 6 tests: tamper-evident audit hash chain, retries, DLQ, export, and RBAC."""
from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal
from app.main import app
from app.models.audit import AuditLog
from app.models.dead_letter import DeadLetterTask
from app.models.enums import DeadLetterStatus, UserRole
from app.models.user import User
from app.services.audit_service import (
    export_audit_logs_csv,
    record_audit_event,
    sanitize_details,
    verify_audit_chain,
)
from app.services.dead_letter_service import compute_backoff_seconds, record_dead_letter

client = TestClient(app)


def _unique_email(prefix: str) -> str:
    return f"{prefix}.{uuid4().hex[:8]}@example.com"


def _create_user(email: str, password: str, role: UserRole) -> User:
    db = SessionLocal()
    try:
        user = User(
            email=email,
            full_name=f"User {role.value}",
            hashed_password=hash_password(password),
            role=role,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


def _cleanup_user(email: str) -> None:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if user is not None:
            db.delete(user)
            db.commit()
    finally:
        db.close()


def _auth_header(email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _sqlite_audit_session():
    engine = create_engine("sqlite:///:memory:", future=True)
    AuditLog.__table__.create(engine)
    return sessionmaker(bind=engine)()


def test_audit_sanitization_redacts_secrets():
    cleaned = sanitize_details(
        {
            "user": "alice@example.com",
            "password": "secret-value",
            "nested": {"api_key": "tok_abc", "ok": True},
        }
    )
    assert cleaned["user"] == "alice@example.com"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["ok"] is True


def test_audit_hash_chain_valid_and_tamper_detection():
    db = _sqlite_audit_session()
    try:
        e1 = record_audit_event(db, "user.registered", "user", "u1", details={"email": "a@example.com"})
        e2 = record_audit_event(db, "workflow.created", "workflow", "w1", details={"name": "WF1"})
        e3 = record_audit_event(db, "workflow.executed", "workflow", "w1", details={"status": "ok"})
        db.commit()

        assert e2.previous_hash == e1.record_hash
        assert e3.previous_hash == e2.record_hash
        assert verify_audit_chain(db)["valid"] is True

        # Export CSV check
        csv_data = export_audit_logs_csv([e1, e2, e3])
        assert "user.registered" in csv_data
        assert e1.record_hash in csv_data

        # Modify a record -> detected!
        e2.details = {"name": "TAMPERED"}
        db.commit()
        res_tamper = verify_audit_chain(db)
        assert res_tamper["valid"] is False
        assert "tampering" in res_tamper["reason"]

        # Restore e2, then delete e1 -> detected!
        db.delete(e1)
        db.commit()
        res_deleted = verify_audit_chain(db)
        assert res_deleted["valid"] is False
        assert "deletion" in res_deleted["reason"]
    finally:
        db.close()


def test_audit_record_immutable_after_user_deletion():
    """Deleting a user must NOT mutate audit_logs.actor_id or break the SHA-256 hash chain."""
    email = _unique_email("audit_del")
    pw = "StrongPass!123"
    user = _create_user(email, pw, UserRole.ADMIN)
    user_id = user.id

    db = SessionLocal()
    try:
        entry = record_audit_event(
            db,
            action="test.user_deletion_immutability",
            entity_type="user",
            entity_id=str(user_id),
            actor_id=user_id,
            details={"note": "regression check"},
        )
        db.commit()
        entry_id = entry.id
        original_hash = entry.record_hash

        # Delete the user
        u = db.query(User).filter(User.id == user_id).first()
        if u is not None:
            db.delete(u)
            db.commit()

        # Reload audit record and confirm actor_id and hash are untouched
        refreshed = db.query(AuditLog).filter(AuditLog.id == entry_id).first()
        assert refreshed is not None
        assert refreshed.actor_id == user_id
        assert refreshed.record_hash == original_hash

        # Full hash chain remains valid
        assert verify_audit_chain(db)["valid"] is True
    finally:
        db.close()


def test_exponential_backoff_calculation():
    assert compute_backoff_seconds(0, base_delay=2.0, max_delay=60.0) == 2.0
    assert compute_backoff_seconds(1, base_delay=2.0, max_delay=60.0) == 4.0
    assert compute_backoff_seconds(2, base_delay=2.0, max_delay=60.0) == 8.0
    assert compute_backoff_seconds(10, base_delay=2.0, max_delay=60.0) == 60.0


def test_audit_and_dead_letter_apis_rbac():
    admin_email = _unique_email("audit_admin")
    mgr_email = _unique_email("audit_mgr")
    emp_email = _unique_email("audit_emp")
    pw = "StrongPass!123"
    dlq_id = None
    try:
        _create_user(admin_email, pw, UserRole.ADMIN)
        _create_user(mgr_email, pw, UserRole.MANAGER)
        _create_user(emp_email, pw, UserRole.EMPLOYEE)

        admin_hdr = _auth_header(admin_email, pw)
        mgr_hdr = _auth_header(mgr_email, pw)
        emp_hdr = _auth_header(emp_email, pw)

        # Create a dead-letter entry
        db = SessionLocal()
        try:
            task_key = f"celery-{uuid4().hex[:8]}"
            dlq = record_dead_letter(
                db,
                task_name="autoops.execute_workflow",
                error_message="Connection timed out after 3 retries",
                payload={"execution_id": None},
                celery_task_id=task_key,
                retry_count=3,
            )
            # Duplicate celery_task_id returns existing OPEN row
            dlq_dup = record_dead_letter(
                db,
                task_name="autoops.execute_workflow",
                error_message="dup",
                celery_task_id=task_key,
                retry_count=3,
            )
            assert dlq_dup.id == dlq.id
            dlq_id = str(dlq.id)
        finally:
            db.close()

        # RBAC: EMPLOYEE blocked from audit & DLQ
        assert client.get("/api/v1/audit-logs", headers=emp_hdr).status_code == 403
        assert client.get("/api/v1/dead-letters", headers=emp_hdr).status_code == 403

        # RBAC: MANAGER can read/export audit logs, blocked from verify & DLQ
        assert client.get("/api/v1/audit-logs", headers=mgr_hdr).status_code == 200
        assert client.get("/api/v1/audit-logs/export?format=json", headers=mgr_hdr).status_code == 200
        assert client.get("/api/v1/audit-logs/export?format=csv", headers=mgr_hdr).status_code == 200
        assert client.post("/api/v1/audit-logs/verify", headers=mgr_hdr).status_code == 403
        assert client.get("/api/v1/dead-letters", headers=mgr_hdr).status_code == 403

        # ADMIN can verify audit chain and manage dead-letter tasks
        verify_resp = client.post("/api/v1/audit-logs/verify", headers=admin_hdr)
        assert verify_resp.status_code == 200
        assert verify_resp.json()["valid"] is True

        dlq_list = client.get("/api/v1/dead-letters", headers=admin_hdr)
        assert dlq_list.status_code == 200
        assert any(item["id"] == dlq_id for item in dlq_list.json())

        # Discard dead-letter task
        disc = client.post(f"/api/v1/dead-letters/{dlq_id}/discard", headers=admin_hdr)
        assert disc.status_code == 200
        assert disc.json()["status"] == DeadLetterStatus.DISCARDED.value

        # Duplicate discard/retry rejected (409)
        assert client.post(f"/api/v1/dead-letters/{dlq_id}/retry", headers=admin_hdr).status_code == 409
    finally:
        for e in (admin_email, mgr_email, emp_email):
            _cleanup_user(e)
