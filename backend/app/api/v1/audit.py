"""Audit logging and reporting REST APIs (ADMIN and MANAGER only)."""
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.audit import AuditLogResponse, AuditVerifyResponse
from app.services.audit_service import export_audit_logs_csv, verify_audit_chain

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


def _apply_filters(
    query,
    action: str | None = None,
    entity_type: str | None = None,
    actor_id: UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
):
    if action:
        query = query.filter(AuditLog.action == action)
    if entity_type:
        query = query.filter(AuditLog.entity_type == entity_type)
    if actor_id:
        query = query.filter(AuditLog.actor_id == actor_id)
    if date_from:
        query = query.filter(AuditLog.created_at >= date_from)
    if date_to:
        query = query.filter(AuditLog.created_at <= date_to)
    return query


@router.get(
    "",
    response_model=list[AuditLogResponse],
    summary="List audit logs with pagination and filtering (ADMIN/MANAGER)",
)
def list_audit_logs(
    action: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    actor_id: UUID | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
) -> list[AuditLog]:
    query = _apply_filters(db.query(AuditLog), action, entity_type, actor_id, date_from, date_to)
    return query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).offset(skip).limit(limit).all()


@router.get(
    "/export",
    summary="Export filtered audit logs as CSV or JSON (ADMIN/MANAGER)",
)
def export_audit_logs(
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    action: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    actor_id: UUID | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    query = _apply_filters(db.query(AuditLog), action, entity_type, actor_id, date_from, date_to)
    entries = query.order_by(AuditLog.created_at.asc(), AuditLog.id.asc()).all()
    if format == "json":
        return JSONResponse(
            content=[AuditLogResponse.model_validate(e).model_dump(mode="json") for e in entries]
        )
    csv_text = export_audit_logs_csv(entries)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit_logs.csv"},
    )


@router.post(
    "/verify",
    response_model=AuditVerifyResponse,
    summary="Verify integrity of the SHA-256 audit log hash chain (ADMIN only)",
)
def verify_audit_logs(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN)),
) -> dict:
    return verify_audit_chain(db)


@router.get(
    "/{log_id}",
    response_model=AuditLogResponse,
    summary="Get a single audit log entry by ID (ADMIN/MANAGER)",
)
def get_audit_log(
    log_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
) -> AuditLog:
    entry = db.query(AuditLog).filter(AuditLog.id == log_id).first()
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit log not found")
    return entry
