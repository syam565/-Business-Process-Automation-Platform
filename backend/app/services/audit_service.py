"""Centralized tamper-evident audit logging service using SHA-256 hash chaining."""
import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.audit import AuditLog

GENESIS_HASH = "0" * 64
SENSITIVE_KEYS = {
    "password",
    "hashed_password",
    "current_password",
    "new_password",
    "secret",
    "token",
    "access_token",
    "api_key",
    "apikey",
    "private_key",
    "credentials",
    "credentials_json",
    "authorization",
}


def sanitize_details(data: dict[str, Any] | None) -> dict[str, Any]:
    """Recursively redact sensitive keys before writing to audit logs."""
    if not data:
        return {}
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        if k.lower() in SENSITIVE_KEYS:
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = sanitize_details(v)
        elif isinstance(v, list):
            cleaned[k] = [sanitize_details(i) if isinstance(i, dict) else i for i in v]
        else:
            cleaned[k] = v
    return cleaned


def compute_record_hash(
    previous_hash: str,
    action: str,
    entity_type: str,
    entity_id: str | None,
    actor_id: str | None,
    details: dict[str, Any],
    created_at_iso: str,
) -> str:
    """Compute canonical SHA-256 hash for an audit log entry."""
    canonical_payload = {
        "previous_hash": previous_hash,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id or "",
        "actor_id": actor_id or "",
        "details": details,
        "created_at": created_at_iso,
    }
    serialized = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def record_audit_event(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    actor_id: UUID | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append a tamper-evident audit record chained to the previous record hash.

    Uses a PostgreSQL advisory transaction lock when available to prevent chain forks
    under concurrent writes.
    """
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(777001)"))

    last_entry = db.query(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).first()
    previous_hash = last_entry.record_hash if last_entry is not None else GENESIS_HASH
    sanitized = sanitize_details(details)
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    record_hash = compute_record_hash(
        previous_hash=previous_hash,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_id=str(actor_id) if actor_id else None,
        details=sanitized,
        created_at_iso=now_iso,
    )

    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=sanitized,
        previous_hash=previous_hash,
        record_hash=record_hash,
        created_at=now,
    )
    db.add(entry)
    db.flush()
    return entry


def verify_audit_chain(db: Session) -> dict[str, Any]:
    """Verify the entire SHA-256 audit log hash chain from genesis to head."""
    entries = db.query(AuditLog).order_by(AuditLog.created_at.asc(), AuditLog.id.asc()).all()
    expected_prev = GENESIS_HASH

    for index, entry in enumerate(entries):
        if entry.previous_hash != expected_prev:
            return {
                "valid": False,
                "checked": len(entries),
                "broken_at_index": index,
                "broken_record_id": str(entry.id),
                "reason": "previous_hash mismatch (possible deletion or reordering)",
            }

        created_iso = entry.created_at.astimezone(timezone.utc).isoformat()
        recomputed = compute_record_hash(
            previous_hash=entry.previous_hash,
            action=entry.action,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            actor_id=str(entry.actor_id) if entry.actor_id else None,
            details=entry.details or {},
            created_at_iso=created_iso,
        )
        if recomputed != entry.record_hash:
            return {
                "valid": False,
                "checked": len(entries),
                "broken_at_index": index,
                "broken_record_id": str(entry.id),
                "reason": "record_hash mismatch (possible tampering)",
            }

        expected_prev = entry.record_hash

    return {
        "valid": True,
        "checked": len(entries),
        "broken_at_index": None,
        "broken_record_id": None,
        "reason": None,
    }


def export_audit_logs_csv(entries: list[AuditLog]) -> str:
    """Export audit log entries as a CSV report string."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["id", "created_at", "action", "entity_type", "entity_id", "actor_id", "previous_hash", "record_hash", "details"]
    )
    for e in entries:
        writer.writerow(
            [
                str(e.id),
                e.created_at.isoformat(),
                e.action,
                e.entity_type,
                e.entity_id or "",
                str(e.actor_id) if e.actor_id else "",
                e.previous_hash or "",
                e.record_hash,
                json.dumps(e.details or {}, sort_keys=True),
            ]
        )
    return buf.getvalue()
