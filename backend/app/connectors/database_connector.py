"""Secure Database connector using parameterized SQLAlchemy queries."""
import re
from typing import Any

from sqlalchemy import create_engine, text

from app.connectors.base import BaseConnector, ConnectorError

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _validate_identifier(name: str) -> str:
    if not name or not _IDENT_RE.match(name):
        raise ConnectorError(f"Invalid SQL identifier: {name!r}")
    return name


class DatabaseConnector(BaseConnector):
    """Executes safe, parameterized SELECT and INSERT operations."""

    def _engine(self):
        url = self.config.get("connection_url")
        if not url:
            raise ConnectorError("connection_url is required for Database connector")
        return create_engine(url, pool_pre_ping=True, future=True)

    def test_connection(self) -> dict[str, Any]:
        engine = self._engine()
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return {"status": "ok", "connector": "database"}
        except Exception as exc:
            raise ConnectorError(f"Database connection test failed: {exc}") from exc
        finally:
            engine.dispose()

    def read_records(self, params: dict[str, Any]) -> dict[str, Any]:
        table = _validate_identifier(params.get("table", ""))
        filters = params.get("filters") or {}
        limit = min(int(params.get("limit", 100)), 1000)

        where_clauses = []
        bind_params: dict[str, Any] = {"_limit": limit}
        for idx, (col, val) in enumerate(filters.items()):
            safe_col = _validate_identifier(col)
            param_name = f"p_{idx}"
            where_clauses.append(f"{safe_col} = :{param_name}")
            bind_params[param_name] = val

        sql = f"SELECT * FROM {table}"
        if where_clauses:
            sql += " WHERE " + " AND ".join(where_clauses)
        sql += " LIMIT :_limit"

        engine = self._engine()
        try:
            with engine.connect() as conn:
                rows = [dict(r) for r in conn.execute(text(sql), bind_params).mappings().all()]
            return {"status": "ok", "table": table, "rows": rows, "count": len(rows)}
        except Exception as exc:
            raise ConnectorError(f"Database read failed: {exc}") from exc
        finally:
            engine.dispose()

    def insert_record(self, params: dict[str, Any]) -> dict[str, Any]:
        table = _validate_identifier(params.get("table", ""))
        data = params.get("data") or {}
        if not data:
            raise ConnectorError("insert requires non-empty data dictionary")

        cols = [_validate_identifier(c) for c in data.keys()]
        placeholders = [f":{c}" for c in cols]
        sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(placeholders)})"

        engine = self._engine()
        try:
            with engine.begin() as conn:
                conn.execute(text(sql), data)
            return {"status": "ok", "table": table, "inserted": 1}
        except Exception as exc:
            raise ConnectorError(f"Database insert failed: {exc}") from exc
        finally:
            engine.dispose()

    def execute(self, operation: str, params: dict[str, Any]) -> dict[str, Any]:
        if operation == "read":
            return self.read_records(params)
        if operation == "insert":
            return self.insert_record(params)
        raise ConnectorError(f"Unsupported Database connector operation: {operation}")
