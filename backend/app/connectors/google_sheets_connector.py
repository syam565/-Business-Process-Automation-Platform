"""Google Sheets connector (REST API v4 via httpx)."""
from typing import Any

import httpx

from app.connectors.base import BaseConnector, ConnectorError

SHEETS_API_BASE = "https://sheets.googleapis.com/v4/spreadsheets"


class GoogleSheetsConnector(BaseConnector):
    """Reads, appends, and updates rows in Google Sheets using OAuth/API credentials."""

    def _headers(self) -> dict[str, str]:
        token = self.config.get("access_token") or self.config.get("token")
        if not token:
            raise ConnectorError("Google Sheets access_token is required")
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def _spreadsheet_id(self, params: dict[str, Any] | None = None) -> str:
        sid = (params or {}).get("spreadsheet_id") or self.config.get("spreadsheet_id")
        if not sid:
            raise ConnectorError("spreadsheet_id is required")
        return sid

    def test_connection(self) -> dict[str, Any]:
        sid = self._spreadsheet_id()
        url = f"{SHEETS_API_BASE}/{sid}"
        try:
            with httpx.Client(timeout=10) as client:
                resp = client.get(url, headers=self._headers(), params={"fields": "properties.title"})
            if resp.status_code >= 400:
                raise ConnectorError(f"Google Sheets API error: {resp.status_code}")
            title = resp.json().get("properties", {}).get("title", "")
            return {"status": "ok", "connector": "google_sheets", "title": title}
        except ConnectorError:
            raise
        except Exception as exc:
            raise ConnectorError(f"Google Sheets connection failed: {exc}") from exc

    def read_range(self, params: dict[str, Any]) -> dict[str, Any]:
        sid = self._spreadsheet_id(params)
        cell_range = params.get("range", "Sheet1!A1:Z100")
        url = f"{SHEETS_API_BASE}/{sid}/values/{cell_range}"
        try:
            with httpx.Client(timeout=10) as client:
                resp = client.get(url, headers=self._headers())
            if resp.status_code >= 400:
                raise ConnectorError(f"Google Sheets read failed: {resp.status_code}")
            values = resp.json().get("values", [])
            return {"status": "ok", "range": cell_range, "values": values, "count": len(values)}
        except ConnectorError:
            raise
        except Exception as exc:
            raise ConnectorError(f"Google Sheets read error: {exc}") from exc

    def append_rows(self, params: dict[str, Any]) -> dict[str, Any]:
        sid = self._spreadsheet_id(params)
        cell_range = params.get("range", "Sheet1!A1")
        rows = params.get("rows") or []
        url = f"{SHEETS_API_BASE}/{sid}/values/{cell_range}:append"
        try:
            with httpx.Client(timeout=10) as client:
                resp = client.post(
                    url,
                    headers=self._headers(),
                    params={"valueInputOption": "USER_ENTERED"},
                    json={"values": rows},
                )
            if resp.status_code >= 400:
                raise ConnectorError(f"Google Sheets append failed: {resp.status_code}")
            return {"status": "ok", "appended": len(rows), "range": cell_range}
        except ConnectorError:
            raise
        except Exception as exc:
            raise ConnectorError(f"Google Sheets append error: {exc}") from exc

    def update_rows(self, params: dict[str, Any]) -> dict[str, Any]:
        sid = self._spreadsheet_id(params)
        cell_range = params.get("range", "Sheet1!A1")
        rows = params.get("rows") or []
        url = f"{SHEETS_API_BASE}/{sid}/values/{cell_range}"
        try:
            with httpx.Client(timeout=10) as client:
                resp = client.put(
                    url,
                    headers=self._headers(),
                    params={"valueInputOption": "USER_ENTERED"},
                    json={"values": rows},
                )
            if resp.status_code >= 400:
                raise ConnectorError(f"Google Sheets update failed: {resp.status_code}")
            return {"status": "ok", "updated": len(rows), "range": cell_range}
        except ConnectorError:
            raise
        except Exception as exc:
            raise ConnectorError(f"Google Sheets update error: {exc}") from exc

    def execute(self, operation: str, params: dict[str, Any]) -> dict[str, Any]:
        if operation == "read":
            return self.read_range(params)
        if operation == "append":
            return self.append_rows(params)
        if operation == "update":
            return self.update_rows(params)
        raise ConnectorError(f"Unsupported Google Sheets operation: {operation}")
