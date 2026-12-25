"""Base abstract connector interface."""
from abc import ABC, abstractmethod
from typing import Any


class ConnectorError(Exception):
    """Raised when a connector operation fails."""


class BaseConnector(ABC):
    """Abstract base class for all AutoOps Studio connectors."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    @abstractmethod
    def test_connection(self) -> dict[str, Any]:
        """Validate connectivity and credentials for this connector."""

    @abstractmethod
    def execute(self, operation: str, params: dict[str, Any]) -> dict[str, Any]:
        """Execute a named operation on this connector."""
