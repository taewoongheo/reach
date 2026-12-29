"""add experiments and stops

Revision ID: e5b07c3d1f48
Revises: d18f4b6a92c7
Create Date: 2026-12-29 23:50:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e5b07c3d1f48"
down_revision: str | Sequence[str] | None = "d18f4b6a92c7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

IS_EITHER = "(content_id IS NULL) = (only_step IS NOT NULL AND input IS NOT NULL)"


def upgrade() -> None:
    op.add_column("runs", sa.Column("stop_after", sa.String(), nullable=True))
    op.add_column("runs", sa.Column("only_step", sa.String(), nullable=True))
    op.add_column("runs", sa.Column("input", postgresql.JSONB(), nullable=True))
    op.alter_column("runs", "content_id", nullable=True)
    op.create_check_constraint("runs_content_or_experiment", "runs", IS_EITHER)


def downgrade() -> None:
    op.drop_constraint("runs_content_or_experiment", "runs")
    op.alter_column("runs", "content_id", nullable=False)
    op.drop_column("runs", "input")
    op.drop_column("runs", "only_step")
    op.drop_column("runs", "stop_after")
