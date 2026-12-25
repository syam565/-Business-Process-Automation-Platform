"""Phase 3 tests: Argon2 hashing, JWT, core ORM models, auth flow, and RBAC."""
from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.db.base import Base
from app.db.session import SessionLocal
from app.main import app
from app.models import (
    Approval,
    AuditLog,
    Connector,
    DeadLetterTask,
    ExecutionStep,
    RevokedToken,
    User,
    UserRole,
    Workflow,
    WorkflowExecution,
    WorkflowVersion,
)

client = TestClient(app)


def _unique_email(prefix: str) -> str:
    return f"{prefix}.{uuid4().hex[:8]}@example.com"


def _create_user_in_db(email: str, password: str, role: UserRole) -> User:
    db = SessionLocal()
    try:
        user = User(
            email=email,
            full_name=f"Test {role.value}",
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


def _login_token(email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_argon2_password_hashing():
    plain = "StrongPass!234"
    hashed = hash_password(plain)
    assert hashed != plain
    assert hashed.startswith("$argon2")
    assert verify_password(plain, hashed) is True
    assert verify_password("WrongPass!234", hashed) is False
    assert verify_password(plain, "not-a-valid-hash") is False


def test_jwt_create_decode_and_expiry():
    token, jti, expires_at = create_access_token(
        subject=str(uuid4()),
        role=UserRole.EMPLOYEE.value,
        expires_delta=timedelta(minutes=5),
    )
    payload = decode_access_token(token)
    assert payload["jti"] == jti
    assert payload["role"] == "EMPLOYEE"
    assert expires_at is not None

    expired_token, _, _ = create_access_token(
        subject=str(uuid4()),
        role=UserRole.EMPLOYEE.value,
        expires_delta=timedelta(seconds=-1),
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired_token)


def test_core_models_registered():
    table_names = set(Base.metadata.tables.keys())
    expected = {
        User.__tablename__,
        RevokedToken.__tablename__,
        Workflow.__tablename__,
        WorkflowVersion.__tablename__,
        WorkflowExecution.__tablename__,
        ExecutionStep.__tablename__,
        Approval.__tablename__,
        Connector.__tablename__,
        AuditLog.__tablename__,
        DeadLetterTask.__tablename__,
    }
    assert expected.issubset(table_names)


def test_auth_lifecycle_and_privilege_escalation_prevention():
    email = _unique_email("emp")
    password = "EmployeePass!123"
    new_password = "NewEmployeePass!456"
    try:
        # Register (even if caller attempts to pass role=ADMIN, backend ignores it)
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "full_name": "Jane Employee",
                "password": password,
                "role": "ADMIN",
            },
        )
        assert reg.status_code == 201, reg.text
        data = reg.json()
        assert data["role"] == "EMPLOYEE"
        assert "hashed_password" not in data

        # Duplicate registration rejected
        dup = client.post(
            "/api/v1/auth/register",
            json={"email": email, "full_name": "Jane Dup", "password": password},
        )
        assert dup.status_code == 409

        # Wrong password rejected
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "wrong-password"},
        )
        assert bad_login.status_code == 401

        # Login & /me
        token = _login_token(email, password)
        headers = {"Authorization": f"Bearer {token}"}
        me = client.get("/api/v1/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["email"] == email

        # Change password
        cp = client.post(
            "/api/v1/auth/change-password",
            headers=headers,
            json={"current_password": password, "new_password": new_password},
        )
        assert cp.status_code == 200

        # Old password no longer works, new password works
        assert (
            client.post("/api/v1/auth/login", json={"email": email, "password": password}).status_code
            == 401
        )
        new_token = _login_token(email, new_password)
        new_headers = {"Authorization": f"Bearer {new_token}"}

        # Logout revokes token
        logout_resp = client.post("/api/v1/auth/logout", headers=new_headers)
        assert logout_resp.status_code == 200
        assert client.get("/api/v1/auth/me", headers=new_headers).status_code == 401
    finally:
        _cleanup_user(email)


def test_rbac_user_management():
    admin_email = _unique_email("admin")
    manager_email = _unique_email("mgr")
    employee_email = _unique_email("emp2")
    created_email = _unique_email("created")
    pw = "StrongPass!789"

    try:
        admin = _create_user_in_db(admin_email, pw, UserRole.ADMIN)
        _create_user_in_db(manager_email, pw, UserRole.MANAGER)
        emp = _create_user_in_db(employee_email, pw, UserRole.EMPLOYEE)

        admin_hdr = {"Authorization": f"Bearer {_login_token(admin_email, pw)}"}
        mgr_hdr = {"Authorization": f"Bearer {_login_token(manager_email, pw)}"}
        emp_hdr = {"Authorization": f"Bearer {_login_token(employee_email, pw)}"}

        # Unauthenticated blocked
        assert client.get("/api/v1/users").status_code == 401

        # EMPLOYEE cannot list users or create users
        assert client.get("/api/v1/users", headers=emp_hdr).status_code == 403
        assert (
            client.post(
                "/api/v1/users",
                headers=emp_hdr,
                json={"email": created_email, "full_name": "X", "password": pw, "role": "ADMIN"},
            ).status_code
            == 403
        )
        # EMPLOYEE cannot view another user
        assert client.get(f"/api/v1/users/{admin.id}", headers=emp_hdr).status_code == 403
        # EMPLOYEE can view self
        assert client.get(f"/api/v1/users/{emp.id}", headers=emp_hdr).status_code == 200

        # MANAGER can list users, cannot create or promote
        assert client.get("/api/v1/users", headers=mgr_hdr).status_code == 200
        assert (
            client.patch(
                f"/api/v1/users/{emp.id}/role",
                headers=mgr_hdr,
                json={"role": "ADMIN"},
            ).status_code
            == 403
        )

        # ADMIN can create user, update role, and deactivate another user
        create_resp = client.post(
            "/api/v1/users",
            headers=admin_hdr,
            json={"email": created_email, "full_name": "Created User", "password": pw, "role": "MANAGER"},
        )
        assert create_resp.status_code == 201, create_resp.text
        created_id = create_resp.json()["id"]

        role_resp = client.patch(
            f"/api/v1/users/{created_id}/role",
            headers=admin_hdr,
            json={"role": "EMPLOYEE"},
        )
        assert role_resp.status_code == 200
        assert role_resp.json()["role"] == "EMPLOYEE"

        # ADMIN cannot deactivate self
        self_deact = client.patch(
            f"/api/v1/users/{admin.id}/status",
            headers=admin_hdr,
            json={"is_active": False},
        )
        assert self_deact.status_code == 400
    finally:
        for e in (admin_email, manager_email, employee_email, created_email):
            _cleanup_user(e)
