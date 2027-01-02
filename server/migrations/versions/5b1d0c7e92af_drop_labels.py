"""drop labels

Revision ID: 5b1d0c7e92af
Revises: 660efac4c628
Create Date: 2027-01-02 22:54:55.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "5b1d0c7e92af"
down_revision: str | Sequence[str] | None = "660efac4c628"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column("plans", "labels")
    op.drop_column("formats", "labels")


def downgrade() -> None:
    """Downgrade schema. What the labels were is lost, so they come back empty."""
    empty = {"formats": "[]", "plans": "{}"}
    for table, value in empty.items():
        labels = sa.Column("labels", postgresql.JSONB(), server_default=value, nullable=False)
        op.add_column(table, labels)
        op.alter_column(table, "labels", server_default=None)
