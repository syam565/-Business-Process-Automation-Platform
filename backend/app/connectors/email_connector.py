"""SMTP/IMAP Email connector with template rendering."""
import email
import imaplib
import smtplib
from email.message import EmailMessage
from string import Template
from typing import Any

from app.connectors.base import BaseConnector, ConnectorError


class EmailConnector(BaseConnector):
    """Supports SMTP email sending, IMAP reading, and safe string templates."""

    def render_template(self, template_str: str, variables: dict[str, Any]) -> str:
        """Render a template safely using string.Template (no eval)."""
        return Template(template_str).safe_substitute(variables)

    def test_connection(self) -> dict[str, Any]:
        smtp_host = self.config.get("smtp_host")
        smtp_port = int(self.config.get("smtp_port", 587))
        if not smtp_host:
            raise ConnectorError("smtp_host is required for Email connector")
        try:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=5) as server:
                if self.config.get("use_tls", True):
                    server.starttls()
                username = self.config.get("username")
                password = self.config.get("password")
                if username and password:
                    server.login(username, password)
            return {"status": "ok", "connector": "email", "smtp_host": smtp_host}
        except Exception as exc:
            raise ConnectorError(f"Email connection test failed: {exc}") from exc

    def send_email(self, params: dict[str, Any]) -> dict[str, Any]:
        to_addr = params.get("to")
        subject_tpl = params.get("subject", "AutoOps Notification")
        body_tpl = params.get("body", "")
        variables = params.get("variables") or {}

        if not to_addr:
            raise ConnectorError("Email 'to' address is required")

        msg = EmailMessage()
        msg["From"] = self.config.get("from_email", self.config.get("username", "noreply@autoops.local"))
        msg["To"] = to_addr
        msg["Subject"] = self.render_template(subject_tpl, variables)
        msg.set_content(self.render_template(body_tpl, variables))

        smtp_host = self.config.get("smtp_host")
        smtp_port = int(self.config.get("smtp_port", 587))
        try:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                if self.config.get("use_tls", True):
                    server.starttls()
                username = self.config.get("username")
                password = self.config.get("password")
                if username and password:
                    server.login(username, password)
                server.send_message(msg)
            return {"status": "sent", "to": to_addr, "subject": msg["Subject"]}
        except Exception as exc:
            raise ConnectorError(f"Failed to send email: {exc}") from exc

    def read_emails(self, params: dict[str, Any]) -> dict[str, Any]:
        imap_host = self.config.get("imap_host")
        imap_port = int(self.config.get("imap_port", 993))
        mailbox = params.get("mailbox", "INBOX")
        limit = int(params.get("limit", 10))
        if not imap_host:
            raise ConnectorError("imap_host is required to read emails")

        try:
            with imaplib.IMAP4_SSL(imap_host, imap_port) as mail:
                username = self.config.get("username")
                password = self.config.get("password")
                if username and password:
                    mail.login(username, password)
                mail.select(mailbox)
                _, data = mail.search(None, "ALL")
                ids = (data[0].split() if data and data[0] else [])[-limit:]
                messages = []
                for msg_id in ids:
                    _, msg_data = mail.fetch(msg_id, "(RFC822)")
                    if msg_data and isinstance(msg_data[0], tuple):
                        parsed = email.message_from_bytes(msg_data[0][1])
                        messages.append(
                            {
                                "id": msg_id.decode("utf-8", errors="ignore"),
                                "from": parsed.get("From", ""),
                                "subject": parsed.get("Subject", ""),
                            }
                        )
                return {"status": "ok", "count": len(messages), "messages": messages}
        except Exception as exc:
            raise ConnectorError(f"Failed to read emails: {exc}") from exc

    def execute(self, operation: str, params: dict[str, Any]) -> dict[str, Any]:
        if operation == "send":
            return self.send_email(params)
        if operation == "read":
            return self.read_emails(params)
        raise ConnectorError(f"Unsupported Email connector operation: {operation}")
