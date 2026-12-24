"""Initial baseline migration for AutoOps Studio.

Revision ID: 0001_initial_baseline
Revises:
Create Date: 2026-12-24
"""
from typing import Sequence, Union

revision: str = "0001_initial_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Baseline revision before domain models are added in Phase 3."""
    pass


def downgrade() -> None:
    """Revert baseline revision."""
    pass
