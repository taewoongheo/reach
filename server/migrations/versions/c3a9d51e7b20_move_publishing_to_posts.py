"""move publishing from contents to posts

Revision ID: c3a9d51e7b20
Revises: 34b6172bc2d6
Create Date: 2026-12-29 21:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3a9d51e7b20"
down_revision: str | Sequence[str] | None = "34b6172bc2d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NUMBERS = ("views", "likes", "comments", "shares", "saves")


def moved_columns() -> list[sa.Column]:
    numbers = [sa.Column(name, sa.Integer(), nullable=True) for name in NUMBERS]
    return [*numbers, sa.Column("measured_at", sa.DateTime(timezone=True), nullable=True)]


def upgrade() -> None:
    op.create_table(
        "posts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_id", sa.Uuid(), nullable=False),
        sa.Column("platform", sa.String(length=20), nullable=False),
        sa.Column("url", sa.String(), nullable=False),
        sa.Column("published_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        *moved_columns(),
        sa.ForeignKeyConstraint(["content_id"], ["contents.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("content_id", "platform"),
    )
    # A content had one address, and the platform is part of it. When there is a day but no address,
    # this stops with an error instead of losing the day and the numbers.
    names = ", ".join([*NUMBERS, "measured_at"])
    op.execute(f"""
        INSERT INTO posts (id, content_id, platform, url, published_on, {names})
        SELECT gen_random_uuid(), id,
               CASE WHEN published_url ILIKE '%youtu%' THEN 'youtube'
                    WHEN published_url ILIKE '%instagram%' THEN 'instagram'
                    ELSE 'tiktok' END,
               published_url, published_on, {names}
        FROM contents WHERE published_on IS NOT NULL
    """)
    for name in ("published_on", "published_url", *NUMBERS, "measured_at"):
        op.drop_column("contents", name)


def downgrade() -> None:
    op.add_column("contents", sa.Column("published_on", sa.Date(), nullable=True))
    op.add_column("contents", sa.Column("published_url", sa.String(), nullable=True))
    for column in moved_columns():
        op.add_column("contents", column)
    # Only one post fits. The first one stays.
    copied = ", ".join(f"{name} = first.{name}" for name in [*NUMBERS, "measured_at"])
    op.execute(f"""
        UPDATE contents SET published_on = first.published_on, published_url = first.url, {copied}
        FROM (SELECT DISTINCT ON (content_id) * FROM posts ORDER BY content_id, created_at) first
        WHERE first.content_id = contents.id
    """)
    op.drop_table("posts")
