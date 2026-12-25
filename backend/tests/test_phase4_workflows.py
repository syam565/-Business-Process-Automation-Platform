"""Phase 4 tests: rule evaluator, workflow CRUD, versioning, execution, idempotency, RBAC."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app
from app.models.user import User
from app.models.enums import UserRole
from app.schemas.workflow import ConditionGroup
from app.services.rule_evaluator import evaluate_condition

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


def test_rule_evaluator_all_operators():
    ctx = {
        "amount": 500,
        "status": "approved",
        "department": "finance",
        "tags": ["urgent", "q4"],
        "meta": {"region": "IN"},
    }
    cases = [
        ({"field": "status", "operator": "equals", "value": "approved"}, True),
        ({"field": "status", "operator": "not_equals", "value": "rejected"}, True),
        ({"field": "amount", "operator": "greater_than", "value": 400}, True),
        ({"field": "amount", "operator": "less_than", "value": 600}, True),
        ({"field": "amount", "operator": "greater_than_or_equal", "value": 500}, True),
        ({"field": "amount", "operator": "less_than_or_equal", "value": 500}, True),
        ({"field": "department", "operator": "contains", "value": "fin"}, True),
        ({"field": "tags", "operator": "contains", "value": "urgent"}, True),
        ({"field": "department", "operator": "not_contains", "value": "hr"}, True),
        ({"field": "meta.region", "operator": "exists"}, True),
        ({"field": "meta.missing", "operator": "not_exists"}, True),
        ({"field": "amount", "operator": "greater_than", "value": 999}, False),
    ]
    for rule, expected in cases:
        assert evaluate_condition(rule, ctx) is expected, f"Failed for {rule}"


def test_rule_evaluator_nested_and_or():
    ctx = {"amount": 1200, "country": "US", "vip": False}
    nested = {
        "logic": "AND",
        "rules": [
            {"field": "amount", "operator": "greater_than", "value": 1000},
            {
                "logic": "OR",
                "rules": [
                    {"field": "country", "operator": "equals", "value": "US"},
                    {"field": "vip", "operator": "equals", "value": True},
                ],
            },
        ],
    }
    assert evaluate_condition(nested, ctx) is True
    assert evaluate_condition(nested, {"amount": 1200, "country": "UK", "vip": False}) is False


def test_invalid_condition_structure_rejected():
    with pytest.raises(ValidationError):
        ConditionGroup.model_validate({"logic": "XOR", "rules": []})

    with pytest.raises(ValidationError):
        ConditionGroup.model_validate(
            {
                "logic": "AND",
                "rules": [{"field": "amount", "operator": "eval_injection", "value": "1+1"}],
            }
        )


def test_workflow_crud_execution_idempotency_and_failure():
    email = _unique_email("wf_owner")
    pw = "StrongPass!123"
    try:
        _create_user(email, pw, UserRole.EMPLOYEE)
        hdr = _auth_header(email, pw)

        # Create workflow with IF/ELSE branch and sequential actions
        create_resp = client.post(
            "/api/v1/workflows",
            headers=hdr,
            json={
                "name": "Expense Approval Flow",
                "description": "Routes expenses based on amount",
                "definition": {
                    "trigger": {"type": "manual"},
                    "actions": [
                        {
                            "key": "branch_1",
                            "name": "Check Amount",
                            "type": "condition_branch",
                            "condition": {
                                "logic": "AND",
                                "rules": [
                                    {"field": "amount", "operator": "greater_than", "value": 100}
                                ],
                            },
                            "then_actions": [
                                {
                                    "key": "flag_high",
                                    "name": "Flag High Value",
                                    "type": "set_variable",
                                    "config": {"name": "priority", "value": "HIGH"},
                                }
                            ],
                            "else_actions": [
                                {
                                    "key": "flag_low",
                                    "name": "Flag Low Value",
                                    "type": "set_variable",
                                    "config": {"name": "priority", "value": "LOW"},
                                }
                            ],
                        },
                        {
                            "key": "upper_dept",
                            "name": "Uppercase Dept",
                            "type": "transform",
                            "config": {
                                "source": "department",
                                "target": "department_upper",
                                "operation": "upper",
                            },
                        },
                    ],
                },
            },
        )
        assert create_resp.status_code == 201, create_resp.text
        wf_id = create_resp.json()["id"]
        assert create_resp.json()["status"] == "DRAFT"
        assert create_resp.json()["current_version"] == 1

        # Draft workflow cannot execute
        draft_exec = client.post(
            f"/api/v1/workflows/{wf_id}/execute",
            headers=hdr,
            json={"trigger_payload": {"amount": 250, "department": "sales"}},
        )
        assert draft_exec.status_code == 400

        # Activate
        act = client.post(f"/api/v1/workflows/{wf_id}/activate", headers=hdr)
        assert act.status_code == 200
        assert act.json()["status"] == "ACTIVE"

        # Execute with idempotency key
        idem_key = f"idem-{uuid4().hex}"
        ex1 = client.post(
            f"/api/v1/workflows/{wf_id}/execute",
            headers=hdr,
            json={
                "trigger_payload": {"amount": 250, "department": "sales"},
                "idempotency_key": idem_key,
            },
        )
        assert ex1.status_code == 201, ex1.text
        ex1_data = ex1.json()
        assert ex1_data["status"] == "COMPLETED"
        assert ex1_data["result_payload"]["context"]["priority"] == "HIGH"
        assert ex1_data["result_payload"]["context"]["department_upper"] == "SALES"
        assert len(ex1_data["steps"]) >= 3

        # Duplicate call with same idempotency key returns identical execution ID
        ex2 = client.post(
            f"/api/v1/workflows/{wf_id}/execute",
            headers=hdr,
            json={
                "trigger_payload": {"amount": 50, "department": "hr"},
                "idempotency_key": idem_key,
            },
        )
        assert ex2.status_code == 201
        assert ex2.json()["id"] == ex1_data["id"]

        # GET executions list & single execution
        lst = client.get(f"/api/v1/workflows/{wf_id}/executions", headers=hdr)
        assert lst.status_code == 200
        assert len(lst.json()) == 1

        single = client.get(f"/api/v1/executions/{ex1_data['id']}", headers=hdr)
        assert single.status_code == 200

        # Update definition -> bumps version to 2 with a failing step
        upd = client.patch(
            f"/api/v1/workflows/{wf_id}",
            headers=hdr,
            json={
                "definition": {
                    "trigger": {"type": "manual"},
                    "actions": [
                        {
                            "key": "boom",
                            "name": "Simulated Failure",
                            "type": "fail",
                            "config": {"message": "downstream timeout"},
                        }
                    ],
                },
                "change_summary": "Test failure path",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["current_version"] == 2

        fail_exec = client.post(
            f"/api/v1/workflows/{wf_id}/execute",
            headers=hdr,
            json={"trigger_payload": {}},
        )
        assert fail_exec.status_code == 201
        assert fail_exec.json()["status"] == "FAILED"
        assert "downstream timeout" in fail_exec.json()["error_message"]

        # Deactivate & Delete
        deact = client.post(f"/api/v1/workflows/{wf_id}/deactivate", headers=hdr)
        assert deact.status_code == 200
        assert deact.json()["status"] == "PAUSED"

        deleted = client.delete(f"/api/v1/workflows/{wf_id}", headers=hdr)
        assert deleted.status_code == 200
        assert client.get(f"/api/v1/workflows/{wf_id}", headers=hdr).status_code == 404
    finally:
        _cleanup_user(email)


def test_workflow_rbac_and_ownership():
    emp1_email = _unique_email("wf_emp1")
    emp2_email = _unique_email("wf_emp2")
    mgr_email = _unique_email("wf_mgr")
    pw = "StrongPass!123"
    try:
        _create_user(emp1_email, pw, UserRole.EMPLOYEE)
        _create_user(emp2_email, pw, UserRole.EMPLOYEE)
        _create_user(mgr_email, pw, UserRole.MANAGER)

        emp1_hdr = _auth_header(emp1_email, pw)
        emp2_hdr = _auth_header(emp2_email, pw)
        mgr_hdr = _auth_header(mgr_email, pw)

        # Employee 1 creates a private workflow
        wf = client.post(
            "/api/v1/workflows",
            headers=emp1_hdr,
            json={"name": "Emp1 Private Workflow"},
        )
        assert wf.status_code == 201
        wf_id = wf.json()["id"]

        # Employee 2 cannot view, update, or delete Employee 1's workflow
        assert client.get(f"/api/v1/workflows/{wf_id}", headers=emp2_hdr).status_code == 403
        assert (
            client.patch(f"/api/v1/workflows/{wf_id}", headers=emp2_hdr, json={"name": "Hacked"})
            .status_code
            == 403
        )
        assert client.delete(f"/api/v1/workflows/{wf_id}", headers=emp2_hdr).status_code == 403

        # Manager CAN view Employee 1's workflow
        assert client.get(f"/api/v1/workflows/{wf_id}", headers=mgr_hdr).status_code == 200

        # Cleanup
        client.delete(f"/api/v1/workflows/{wf_id}", headers=emp1_hdr)
    finally:
        for e in (emp1_email, emp2_email, mgr_email):
            _cleanup_user(e)
