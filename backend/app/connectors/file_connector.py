"""Secure File connector supporting CSV and Excel (XLSX)."""
import csv
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook

from app.connectors.base import BaseConnector, ConnectorError

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}


class FileConnector(BaseConnector):
    """Reads/writes CSV and XLSX files strictly within a configured base directory."""

    def _base_dir(self) -> Path:
        base = Path(self.config.get("base_dir", "/tmp/autoops_files")).resolve()
        base.mkdir(parents=True, exist_ok=True)
        return base

    def _resolve_safe_path(self, filename: str) -> Path:
        if not filename or "\x00" in filename:
            raise ConnectorError("Invalid filename")
        base = self._base_dir()
        target = (base / filename).resolve()
        if base not in target.parents and target != base:
            raise ConnectorError("Path traversal attempt detected")
        if target.suffix.lower() not in ALLOWED_EXTENSIONS:
            raise ConnectorError(f"Unsupported file extension: {target.suffix}")
        return target

    def test_connection(self) -> dict[str, Any]:
        base = self._base_dir()
        return {"status": "ok", "connector": "file", "base_dir": str(base)}

    def read_file(self, filename: str) -> dict[str, Any]:
        path = self._resolve_safe_path(filename)
        if not path.exists():
            raise ConnectorError(f"File not found: {filename}")

        if path.suffix.lower() == ".csv":
            with path.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            return {"status": "ok", "format": "csv", "rows": rows, "count": len(rows)}

        wb = load_workbook(filename=path, read_only=True, data_only=True)
        try:
            ws = wb.active
            all_rows = list(ws.iter_rows(values_only=True))
            if not all_rows:
                return {"status": "ok", "format": "xlsx", "rows": [], "count": 0}
            headers = [str(h) if h is not None else f"col_{i}" for i, h in enumerate(all_rows[0])]
            rows = [dict(zip(headers, r)) for r in all_rows[1:]]
            return {"status": "ok", "format": "xlsx", "rows": rows, "count": len(rows)}
        finally:
            wb.close()

    def write_file(self, filename: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
        path = self._resolve_safe_path(filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        headers = list(rows[0].keys()) if rows else []

        if path.suffix.lower() == ".csv":
            with path.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=headers)
                if headers:
                    writer.writeheader()
                    writer.writerows(rows)
            return {"status": "ok", "format": "csv", "written": len(rows), "file": filename}

        wb = Workbook()
        ws = wb.active
        if headers:
            ws.append(headers)
            for row in rows:
                ws.append([row.get(h) for h in headers])
        wb.save(filename=path)
        return {"status": "ok", "format": "xlsx", "written": len(rows), "file": filename}

    def execute(self, operation: str, params: dict[str, Any]) -> dict[str, Any]:
        filename = params.get("filename", "")
        if operation == "read":
            return self.read_file(filename)
        if operation == "write":
            return self.write_file(filename, params.get("rows") or [])
        raise ConnectorError(f"Unsupported File connector operation: {operation}")
