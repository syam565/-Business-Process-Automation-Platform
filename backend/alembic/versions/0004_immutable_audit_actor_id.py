"""Drop FK ON DELETE SET NULL on audit_logs.actor_id to preserve immutability.

Revision ID: 0004_immutable_audit_actor_id
Revises: 0003_workflow_idempotency
Create Date: 2026-12-25
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0004_immutable_audit_actor_id"
down_revision: Union[str, None] = "0003_workflow_idempotency"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("audit_logs_actor_id_fkey", "audit_logs", type_="foreignkey")


def downgrade() -> None:
    op.create_foreign_key(
        "audit_logs_actor_id_fkey",
        "audit_logs",
        "users",
        ["actor_id"],
        ["id"],
        ondelete="SET NULL",
    )
