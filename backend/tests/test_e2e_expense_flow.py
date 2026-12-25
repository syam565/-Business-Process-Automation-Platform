"""End-to-end test: Employee ₹15,000 expense request (> ₹10,000 threshold) approval & rejection."""
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app
from app.models.enums import UserRole
from app.models.user import User

client = TestClient(app)


def _unique_email(prefix: str) -> str:
    return f"{prefix}.{uuid4().hex[:8]}@example.com"


def _create_user(email: str, password: str, role: UserRole) -> User:
    db = SessionLocal()
    try:
        user = User(
            email=email,
            full_name=f"E2E {role.value}",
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


def _login_header(email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_e2e_expense_15000_approve_and_reject():
    emp_email = _unique_email("e2e_emp")
    mgr_email = _unique_email("e2e_mgr")
    pw = "StrongPass!123"
    try:
        # 1. Register employee via API
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": emp_email, "full_name": "E2E Employee", "password": pw},
        )
        assert reg.status_code == 201
        _create_user(mgr_email, pw, UserRole.MANAGER)

        emp_hdr = _login_header(emp_email, pw)
        mgr_hdr = _login_header(mgr_email, pw)

        # 2. Create expense workflow with > ₹10,000 threshold condition
        wf = client.post(
            "/api/v1/workflows",
            headers=emp_hdr,
            json={
                "name": "Expense Request Approval",
                "description": "Requires manager approval for amounts > 10000",
                "definition": {
                    "trigger": {"type": "manual"},
                    "conditions": {
                        "logic": "AND",
                        "rules": [
                            {"field": "amount", "operator": "greater_than", "value": 10000}
                        ],
                    },
                    "actions": [
                        {
                            "key": "mgr_approve",
                            "name": "Manager Approval",
                            "type": "approval",
                            "config": {"message": "Approve expense over 10,000", "approver_role": "MANAGER"},
                        },
                        {
                            "key": "mark_reimbursed",
                            "name": "Mark Reimbursed",
                            "type": "set_variable",
                            "config": {"name": "reimbursed", "value": True},
                        },
                    ],
                },
            },
        )
        assert wf.status_code == 201
        wf_id = wf.json()["id"]
        assert client.post(f"/api/v1/workflows/{wf_id}/activate", headers=emp_hdr).status_code == 200

        # 3. Employee submits ₹15,000 expense -> pauses at WAITING_APPROVAL
        ex_approve = client.post(
            f"/api/v1/workflows/{wf_id}/execute",
            headers=emp_hdr,
            json={"trigger_payload": {"amount": 15000, "currency": "INR"}},
        )
        assert ex_approve.status_code == 201
        ex_id = ex_approve.json()["id"]
        assert ex_approve.json()["status"] == "WAITING_APPROVAL"

        # 4. Manager views pending approval and approves
        pending = client.get("/api/v1/approvals?status=PENDING", headers=mgr_hdr).json()
        ap = next(a for a in pending if a["execution_id"] == ex_id)
        ap_res = client.post(
            f"/api/v1/approvals/{ap['id']}/approve",
            headers=mgr_hdr,
            json={"comment": "Approved ₹15,000 expense"},
        )
        assert ap_res.status_code == 200
        assert ap_res.json()["status"] == "APPROVED"

        # 5. Execution resumed and completed
        final_ok = client.get(f"/api/v1/executions/{ex_id}", headers=emp_hdr).json()
        assert final_ok["status"] == "COMPLETED"
        assert final_ok["result_payload"]["context"]["reimbursed"] is True

        # 6. Repeat with rejected ₹15,000 expense
        ex_reject = client.post(
            f"/api/v1/workflows/{wf_id}/execute",
            headers=emp_hdr,
            json={"trigger_payload": {"amount": 15000, "currency": "INR"}},
        )
        ex2_id = ex_reject.json()["id"]
        assert ex_reject.json()["status"] == "WAITING_APPROVAL"

        pending2 = client.get("/api/v1/approvals?status=PENDING", headers=mgr_hdr).json()
        ap2 = next(a for a in pending2 if a["execution_id"] == ex2_id)
        rej_res = client.post(
            f"/api/v1/approvals/{ap2['id']}/reject",
            headers=mgr_hdr,
            json={"comment": "Rejected - missing receipt"},
        )
        assert rej_res.status_code == 200
        assert rej_res.json()["status"] == "REJECTED"

        final_fail = client.get(f"/api/v1/executions/{ex2_id}", headers=emp_hdr).json()
        assert final_fail["status"] == "FAILED"
        assert "missing receipt" in final_fail["error_message"]

        # 7. Cleanup test workflow
        client.delete(f"/api/v1/workflows/{wf_id}", headers=emp_hdr)
    finally:
        _cleanup_user(emp_email)
        _cleanup_user(mgr_email)
