"""Add idempotency_key column to workflow_executions.

Revision ID: 0003_workflow_idempotency
Revises: 0002_auth_and_core_models
Create Date: 2026-12-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_workflow_idempotency"
down_revision: Union[str, None] = "0002_auth_and_core_models"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "workflow_executions",
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
    )
    op.create_index(
        "ix_workflow_executions_idempotency_key",
        "workflow_executions",
        ["idempotency_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_workflow_executions_idempotency_key", table_name="workflow_executions")
    op.drop_column("workflow_executions", "idempotency_key")
