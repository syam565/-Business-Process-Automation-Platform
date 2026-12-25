"""Phase 5 tests: connectors, credential encryption, SSRF/path security, and approval workflows."""
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.connectors.base import ConnectorError
from app.connectors.database_connector import DatabaseConnector, _validate_identifier
from app.connectors.email_connector import EmailConnector
from app.connectors.file_connector import FileConnector
from app.connectors.google_sheets_connector import GoogleSheetsConnector
from app.connectors.webhook_connector import (
    WebhookConnector,
    compute_hmac_signature,
    validate_external_url,
    verify_hmac_signature,
)
from app.core.crypto import decrypt_config, encrypt_config, mask_config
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


def test_credential_encryption_and_masking():
    raw = {"smtp_host": "smtp.example.com", "password": "super-secret-password", "api_key": "tok_123"}
    enc = encrypt_config(raw)
    assert enc["password"].startswith("enc:")
    assert enc["password"] != raw["password"]
    assert enc["smtp_host"] == "smtp.example.com"

    dec = decrypt_config(enc)
    assert dec == raw

    masked = mask_config(enc)
    assert masked["password"] == "***"
    assert masked["api_key"] == "***"
    assert masked["smtp_host"] == "smtp.example.com"


def test_file_connector_csv_xlsx_and_path_traversal(tmp_path: Path):
    conn = FileConnector({"base_dir": str(tmp_path)})
    rows = [{"name": "Alice", "amount": 100}, {"name": "Bob", "amount": 250}]

    # CSV write & read
    conn.write_file("report.csv", rows)
    csv_res = conn.read_file("report.csv")
    assert csv_res["count"] == 2
    assert csv_res["rows"][0]["name"] == "Alice"

    # XLSX write & read
    conn.write_file("report.xlsx", rows)
    xlsx_res = conn.read_file("report.xlsx")
    assert xlsx_res["count"] == 2
    assert xlsx_res["rows"][1]["name"] == "Bob"

    # Path traversal blocked
    with pytest.raises(ConnectorError):
        conn.read_file("../../etc/passwd")

    # Unsupported extension blocked
    with pytest.raises(ConnectorError):
        conn.write_file("script.exe", [])


def test_webhook_ssrf_hmac_and_send():
    with pytest.raises(ConnectorError):
        validate_external_url("http://localhost:8000/api/v1/health")
    with pytest.raises(ConnectorError):
        validate_external_url("http://127.0.0.1/secret")
    with pytest.raises(ConnectorError):
        validate_external_url("file:///etc/passwd")

    body = b'{"event":"test"}'
    sig = compute_hmac_signature("my-secret", body)
    assert verify_hmac_signature("my-secret", body, sig) is True
    assert verify_hmac_signature("my-secret", body, "bad-sig") is False

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    with patch("app.connectors.webhook_connector.validate_external_url", return_value="https://hooks.example.com"), \
         patch("app.connectors.webhook_connector.httpx.Client.request", return_value=mock_resp):
        wc = WebhookConnector({"url": "https://hooks.example.com"})
        res = wc.execute("send", {"payload": {"hello": "world"}})
        assert res["status"] == "ok"
        assert res["status_code"] == 200


def test_email_connector_mocked_send():
    ec = EmailConnector({"smtp_host": "smtp.example.com", "smtp_port": 587, "username": "u", "password": "p"})
    assert ec.render_template("Hello $name!", {"name": "AutoOps"}) == "Hello AutoOps!"

    mock_smtp = MagicMock()
    with patch("app.connectors.email_connector.smtplib.SMTP", return_value=mock_smtp):
        mock_smtp.__enter__.return_value = mock_smtp
        res = ec.execute("send", {"to": "to@example.com", "subject": "Hi $n", "body": "Body", "variables": {"n": "Sam"}})
        assert res["status"] == "sent"
        assert res["subject"] == "Hi Sam"
        mock_smtp.send_message.assert_called_once()


def test_google_sheets_connector_mocked():
    gs = GoogleSheetsConnector({"access_token": "fake-token", "spreadsheet_id": "sheet123"})
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"values": [["A", "B"], ["1", "2"]]}

    with patch("app.connectors.google_sheets_connector.httpx.Client.get", return_value=mock_resp):
        res = gs.execute("read", {"range": "Sheet1!A1:B2"})
        assert res["count"] == 2

    with patch("app.connectors.google_sheets_connector.httpx.Client.post", return_value=mock_resp):
        res = gs.execute("append", {"range": "Sheet1!A1", "rows": [["3", "4"]]})
        assert res["appended"] == 1


def test_database_connector_identifier_validation_and_sqlite(tmp_path: Path):
    with pytest.raises(ConnectorError):
        _validate_identifier("users; DROP TABLE users;--")

    db_file = tmp_path / "test_conn.db"
    db_url = f"sqlite:///{db_file}"
    dc = DatabaseConnector({"connection_url": db_url})
    assert dc.test_connection()["status"] == "ok"


def test_connector_crud_and_secret_masking():
    admin_email = _unique_email("conn_admin")
    emp_email = _unique_email("conn_emp")
    pw = "StrongPass!123"
    try:
        _create_user(admin_email, pw, UserRole.ADMIN)
        _create_user(emp_email, pw, UserRole.EMPLOYEE)
        admin_hdr = _auth_header(admin_email, pw)
        emp_hdr = _auth_header(emp_email, pw)

        # Employee blocked from connector creation
        assert (
            client.post(
                "/api/v1/connectors",
                headers=emp_hdr,
                json={"name": "Blocked", "connector_type": "WEBHOOK", "config": {"url": "https://example.com"}},
            ).status_code
            == 403
        )

        # Admin creates connector with secret
        name = f"Email-{uuid4().hex[:6]}"
        created = client.post(
            "/api/v1/connectors",
            headers=admin_hdr,
            json={
                "name": name,
                "connector_type": "EMAIL_SMTP_IMAP",
                "config": {"smtp_host": "smtp.example.com", "password": "top-secret-password"},
            },
        )
        assert created.status_code == 201, created.text
        c_data = created.json()
        assert c_data["config"]["password"] == "***"
        c_id = c_data["id"]

        # Read & update
        assert client.get(f"/api/v1/connectors/{c_id}", headers=admin_hdr).json()["config"]["password"] == "***"
        upd = client.patch(f"/api/v1/connectors/{c_id}", headers=admin_hdr, json={"is_active": False})
        assert upd.status_code == 200
        assert upd.json()["is_active"] is False

        # Delete
        assert client.delete(f"/api/v1/connectors/{c_id}", headers=admin_hdr).status_code == 200
    finally:
        _cleanup_user(admin_email)
        _cleanup_user(emp_email)


def test_workflow_approval_pause_resume_and_reject():
    emp_email = _unique_email("ap_emp")
    mgr_email = _unique_email("ap_mgr")
    pw = "StrongPass!123"
    try:
        _create_user(emp_email, pw, UserRole.EMPLOYEE)
        _create_user(mgr_email, pw, UserRole.MANAGER)
        emp_hdr = _auth_header(emp_email, pw)
        mgr_hdr = _auth_header(mgr_email, pw)

        # Create workflow: approval -> set_variable("after_approval", "YES")
        wf = client.post(
            "/api/v1/workflows",
            headers=emp_hdr,
            json={
                "name": "Approval Flow",
                "definition": {
                    "trigger": {"type": "manual"},
                    "actions": [
                        {
                            "key": "mgr_approval",
                            "name": "Manager Approval",
                            "type": "approval",
                            "config": {"message": "Approve purchase", "approver_role": "MANAGER"},
                        },
                        {
                            "key": "finalize",
                            "name": "Finalize",
                            "type": "set_variable",
                            "config": {"name": "after_approval", "value": "YES"},
                        },
                    ],
                },
            },
        )
        assert wf.status_code == 201
        wf_id = wf.json()["id"]
        client.post(f"/api/v1/workflows/{wf_id}/activate", headers=emp_hdr)

        # Execute -> pauses in WAITING_APPROVAL
        ex = client.post(f"/api/v1/workflows/{wf_id}/execute", headers=emp_hdr, json={"trigger_payload": {}})
        assert ex.status_code == 201
        ex_id = ex.json()["id"]
        assert ex.json()["status"] == "WAITING_APPROVAL"

        # Find pending approval
        approvals = client.get("/api/v1/approvals?status=PENDING", headers=mgr_hdr).json()
        target = next(a for a in approvals if a["execution_id"] == ex_id)
        approval_id = target["id"]

        # Employee cannot approve
        assert (
            client.post(f"/api/v1/approvals/{approval_id}/approve", headers=emp_hdr, json={"comment": "self"})
            .status_code
            == 403
        )

        # Manager approves -> resumes workflow to COMPLETED
        ap_resp = client.post(
            f"/api/v1/approvals/{approval_id}/approve",
            headers=mgr_hdr,
            json={"comment": "Looks good"},
        )
        assert ap_resp.status_code == 200
        assert ap_resp.json()["status"] == "APPROVED"

        # Duplicate decision rejected (409)
        dup = client.post(
            f"/api/v1/approvals/{approval_id}/reject",
            headers=mgr_hdr,
            json={"comment": "Too late"},
        )
        assert dup.status_code == 409

        # Execution completed remaining action
        final_ex = client.get(f"/api/v1/executions/{ex_id}", headers=emp_hdr).json()
        assert final_ex["status"] == "COMPLETED"
        assert final_ex["result_payload"]["context"]["after_approval"] == "YES"

        # Test rejection path
        ex2 = client.post(f"/api/v1/workflows/{wf_id}/execute", headers=emp_hdr, json={"trigger_payload": {}})
        ex2_id = ex2.json()["id"]
        approvals2 = client.get("/api/v1/approvals?status=PENDING", headers=mgr_hdr).json()
        target2 = next(a for a in approvals2 if a["execution_id"] == ex2_id)
        rej = client.post(
            f"/api/v1/approvals/{target2['id']}/reject",
            headers=mgr_hdr,
            json={"comment": "Budget exceeded"},
        )
        assert rej.status_code == 200
        assert rej.json()["status"] == "REJECTED"

        final_ex2 = client.get(f"/api/v1/executions/{ex2_id}", headers=emp_hdr).json()
        assert final_ex2["status"] == "FAILED"
        assert "Budget exceeded" in final_ex2["error_message"]

        client.delete(f"/api/v1/workflows/{wf_id}", headers=emp_hdr)
    finally:
        _cleanup_user(emp_email)
        _cleanup_user(mgr_email)
