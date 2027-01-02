"""describe formats for people

Revision ID: 660efac4c628
Revises: a7c4e1b93d52
Create Date: 2027-01-02 21:13:17.146033

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "660efac4c628"
down_revision: str | Sequence[str] | None = "a7c4e1b93d52"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("formats", sa.Column("title", sa.String(), server_default="", nullable=False))
    op.add_column("formats", sa.Column("about", sa.String(), server_default="", nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("formats", "about")
    op.drop_column("formats", "title")
