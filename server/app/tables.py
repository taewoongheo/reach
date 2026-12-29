import uuid
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import DateTime, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JobStatus = Literal["queued", "running", "done", "failed", "cancelled"]


class Base(DeclarativeBase):
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        JobStatus: String(20),
    }


class DocumentRow(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    data: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class JobRow(Base):
    """Work that takes too long for an HTTP request. The worker process picks it up."""

    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_status_created_at", "status", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[str]
    payload: Mapped[dict[str, Any]]
    status: Mapped[JobStatus] = mapped_column(default="queued")
    attempts: Mapped[int] = mapped_column(default=0)
    cancel_requested: Mapped[bool] = mapped_column(default=False)

    # The lease: who is working on the job, and until when nobody else may take it.
    locked_by: Mapped[str | None]
    locked_until: Mapped[datetime | None]

    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]


class LLMCallRow(Base):
    """One call to a language model, kept whether it succeeded or not."""

    __tablename__ = "llm_calls"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    step_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    purpose: Mapped[str]
    model: Mapped[str]
    system: Mapped[str]
    prompt: Mapped[str]
    output: Mapped[dict[str, Any] | None]
    error: Mapped[str | None]
    input_tokens: Mapped[int] = mapped_column(default=0)
    cached_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    # The list price of the call. A subscription isn't billed per call, so this is for comparison.
    cost_usd: Mapped[float] = mapped_column(default=0.0)
    duration_ms: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
