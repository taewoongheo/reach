"""add the tables of the plan loop

Revision ID: a7c4e1b93d52
Revises: e5b07c3d1f48
Create Date: 2027-01-01 21:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "a7c4e1b93d52"
down_revision: str | Sequence[str] | None = "e5b07c3d1f48"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KIND = "(content_id IS NULL) = (only_step IS NOT NULL AND input IS NOT NULL)"

created_at = sa.DateTime(timezone=True)
now = sa.text("now()")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "formats",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False, unique=True),
        sa.Column("topic_shape", sa.String(), nullable=False),
        sa.Column("style", sa.String(), nullable=False),
        sa.Column("slots", postgresql.JSONB(), nullable=False),
        sa.Column("searches", postgresql.JSONB(), nullable=False),
        sa.Column("questions", postgresql.JSONB(), nullable=False),
        sa.Column("labels", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", created_at, server_default=now, nullable=False),
    )
    op.create_table(
        "sources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("url", sa.String(), nullable=False, unique=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True)),
        sa.Column("raw", postgresql.JSONB(), nullable=False),
        sa.Column("platform", sa.String(20)),
        sa.Column("account", sa.String()),
        sa.Column("format_id", sa.Uuid(), sa.ForeignKey("formats.id")),
        sa.Column("hook", sa.String()),
        sa.Column("hook_embedding", Vector(384)),
        sa.Column("views", sa.Integer()),
        sa.Column("likes", sa.Integer()),
        sa.Column("saves", sa.Integer()),
        sa.Column("shares", sa.Integer()),
        sa.Column("comments", sa.Integer()),
        sa.Column("measured_at", sa.DateTime(timezone=True)),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", created_at, server_default=now, nullable=False),
    )
    op.create_index("ix_sources_account", "sources", ["account"])
    op.create_table(
        "facts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_id", sa.Uuid(), sa.ForeignKey("sources.id"), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("created_at", created_at, server_default=now, nullable=False),
    )
    op.create_index("ix_facts_source_id", "facts", ["source_id"])
    op.create_table(
        "comments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_id", sa.Uuid(), sa.ForeignKey("sources.id"), nullable=False),
        sa.Column("external_id", sa.String(), nullable=False, unique=True),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("likes", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("created_at", created_at, server_default=now, nullable=False),
    )
    op.create_index("ix_comments_source_id", "comments", ["source_id"])

    op.add_column("runs", sa.Column("settings", postgresql.JSONB(), nullable=True))
    op.drop_constraint("runs_content_or_experiment", "runs")
    op.create_check_constraint(
        "runs_kind", "runs", "num_nonnulls(content_id, only_step, settings) = 1"
    )
    op.create_check_constraint("runs_experiment", "runs", "(only_step IS NULL) = (input IS NULL)")
    op.alter_column("contents", "exercise", nullable=True)

    op.create_table(
        "plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("runs.id"), nullable=False, unique=True),
        sa.Column(
            "content_id", sa.Uuid(), sa.ForeignKey("contents.id"), nullable=False, unique=True
        ),
        sa.Column("format_id", sa.Uuid(), sa.ForeignKey("formats.id"), nullable=False),
        sa.Column("topic", sa.String(), nullable=False),
        sa.Column("script", postgresql.JSONB(), nullable=False),
        sa.Column("reasons", postgresql.JSONB(), nullable=False),
        sa.Column("labels", postgresql.JSONB(), nullable=False),
        sa.Column("is_exploration", sa.Boolean(), nullable=False),
        sa.Column("created_at", created_at, server_default=now, nullable=False),
    )


def downgrade() -> None:
    """Fails while there are plan loops: their runs and contents fit no older table."""
    op.drop_table("plans")
    op.alter_column("contents", "exercise", nullable=False)
    op.drop_constraint("runs_experiment", "runs")
    op.drop_constraint("runs_kind", "runs")
    op.create_check_constraint("runs_content_or_experiment", "runs", OLD_KIND)
    op.drop_column("runs", "settings")
    op.drop_table("comments")
    op.drop_table("facts")
    op.drop_table("sources")
    op.drop_table("formats")
