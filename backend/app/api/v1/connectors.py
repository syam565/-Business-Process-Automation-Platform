"""RBAC-protected Connector CRUD and connection-testing API routes."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.connectors.base import ConnectorError
from app.connectors.registry import build_connector
from app.core.crypto import decrypt_config, encrypt_config, mask_config
from app.db.session import get_db
from app.models.connector import Connector
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.connector import (
    ConnectorCreateRequest,
    ConnectorResponse,
    ConnectorTestResponse,
    ConnectorUpdateRequest,
)

router = APIRouter(prefix="/connectors", tags=["Connectors"])


def _to_response(connector: Connector) -> ConnectorResponse:
    return ConnectorResponse(
        id=connector.id,
        name=connector.name,
        connector_type=connector.connector_type,
        description=connector.description,
        config=mask_config(connector.config or {}),
        is_active=connector.is_active,
        created_by_id=connector.created_by_id,
        created_at=connector.created_at,
        updated_at=connector.updated_at,
    )


def _get_or_404(db: Session, connector_id: UUID) -> Connector:
    conn = db.query(Connector).filter(Connector.id == connector_id).first()
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")
    return conn


@router.post(
    "",
    response_model=ConnectorResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a connector with encrypted credentials (ADMIN/MANAGER)",
)
def create_connector(
    payload: ConnectorCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
) -> ConnectorResponse:
    existing = db.query(Connector).filter(Connector.name == payload.name.strip()).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A connector with this name already exists",
        )

    connector = Connector(
        name=payload.name.strip(),
        connector_type=payload.connector_type,
        description=payload.description,
        config=encrypt_config(payload.config),
        is_active=True,
        created_by_id=current_user.id,
    )
    db.add(connector)
    db.commit()
    db.refresh(connector)
    return _to_response(connector)


@router.get(
    "",
    response_model=list[ConnectorResponse],
    summary="List connectors with masked secrets (ADMIN/MANAGER)",
)
def list_connectors(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
) -> list[ConnectorResponse]:
    items = db.query(Connector).order_by(Connector.created_at.desc()).offset(skip).limit(limit).all()
    return [_to_response(c) for c in items]


@router.get(
    "/{connector_id}",
    response_model=ConnectorResponse,
    summary="Get connector details with masked secrets (ADMIN/MANAGER)",
)
def get_connector(
    connector_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
) -> ConnectorResponse:
    return _to_response(_get_or_404(db, connector_id))


@router.patch(
    "/{connector_id}",
    response_model=ConnectorResponse,
    summary="Update a connector (ADMIN/MANAGER)",
)
def update_connector(
    connector_id: UUID,
    payload: ConnectorUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
) -> ConnectorResponse:
    connector = _get_or_404(db, connector_id)
    if payload.name is not None:
        connector.name = payload.name.strip()
    if payload.description is not None:
        connector.description = payload.description
    if payload.is_active is not None:
        connector.is_active = payload.is_active
    if payload.config is not None:
        merged = dict(connector.config or {})
        merged.update(encrypt_config(payload.config))
        connector.config = merged

    db.commit()
    db.refresh(connector)
    return _to_response(connector)


@router.delete(
    "/{connector_id}",
    response_model=MessageResponse,
    summary="Delete a connector (ADMIN only)",
)
def delete_connector(
    connector_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN)),
) -> MessageResponse:
    connector = _get_or_404(db, connector_id)
    db.delete(connector)
    db.commit()
    return MessageResponse(message="Connector deleted successfully")


@router.post(
    "/{connector_id}/test",
    response_model=ConnectorTestResponse,
    summary="Test connector connectivity (ADMIN/MANAGER)",
)
def test_connector(
    connector_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
) -> ConnectorTestResponse:
    connector = _get_or_404(db, connector_id)
    try:
        decrypted = decrypt_config(connector.config or {})
        instance = build_connector(connector.connector_type, decrypted)
        details = instance.test_connection()
        return ConnectorTestResponse(status="ok", connector_id=connector.id, details=details)
    except ConnectorError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
