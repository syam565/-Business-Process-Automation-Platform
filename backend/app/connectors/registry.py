"""Connector factory registry."""
from typing import Any

from app.connectors.base import BaseConnector, ConnectorError
from app.connectors.database_connector import DatabaseConnector
from app.connectors.email_connector import EmailConnector
from app.connectors.file_connector import FileConnector
from app.connectors.google_sheets_connector import GoogleSheetsConnector
from app.connectors.webhook_connector import WebhookConnector
from app.models.enums import ConnectorType

_REGISTRY: dict[ConnectorType, type[BaseConnector]] = {
    ConnectorType.EMAIL_SMTP_IMAP: EmailConnector,
    ConnectorType.FILE: FileConnector,
    ConnectorType.GOOGLE_SHEETS: GoogleSheetsConnector,
    ConnectorType.DATABASE: DatabaseConnector,
    ConnectorType.WEBHOOK: WebhookConnector,
}


def build_connector(connector_type: ConnectorType, config: dict[str, Any]) -> BaseConnector:
    cls = _REGISTRY.get(connector_type)
    if cls is None:
        raise ConnectorError(f"No connector registered for type: {connector_type}")
    return cls(config)
