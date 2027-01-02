import uuid
from datetime import date, datetime
from typing import Any, Literal

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JobStatus = Literal["queued", "running", "done", "failed", "cancelled"]
RunStatus = Literal["queued", "running", "waiting", "paused", "succeeded", "failed", "cancelled"]
Platform = Literal["tiktok", "youtube", "instagram"]
AssetKind = Literal["image", "video", "audio"]
GenerationStatus = Literal["running", "succeeded", "failed", "cancelled"]
RenderStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
StepStatus = Literal["running", "waiting", "succeeded", "failed", "cancelled"]
SourceKind = Literal["video", "slides", "article", "paper"]

# How many numbers the embedding model turns a text into. Another model may need another size.
EMBEDDING_SIZE = 384


class Base(DeclarativeBase):
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        dict[str, str]: JSONB,
        list[str]: JSONB,
        list[dict[str, Any]]: JSONB,
        JobStatus: String(20),
        RunStatus: String(20),
        Platform: String(20),
        AssetKind: String(20),
        GenerationStatus: String(20),
        RenderStatus: String(20),
        StepStatus: String(20),
        SourceKind: String(20),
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


class ContentRow(Base):
    """One episode, from the first idea to the platforms it is posted on."""

    __tablename__ = "contents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Empty when the content began with an approved plan, which has a topic instead.
    exercise: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # A day without a time, so it is the same day in every time zone.
    scheduled_on: Mapped[date | None]

    runs: Mapped[list["RunRow"]] = relationship(
        lazy="raise", back_populates="content", order_by="RunRow.created_at.desc()"
    )
    posts: Mapped[list["PostRow"]] = relationship(lazy="raise", order_by="PostRow.created_at")
    plan: Mapped["PlanRow | None"] = relationship(lazy="raise", back_populates="content")

    @property
    def title(self) -> str:
        """What people call it: its exercise, or the topic of its plan."""
        return self.exercise or (self.plan.topic if self.plan else "")

    @property
    def plan_run_id(self) -> uuid.UUID | None:
        """The plan run it came from."""
        return self.plan.run_id if self.plan else None

    @property
    def published_on(self) -> date | None:
        """The day it was first posted anywhere."""
        return min((post.published_on for post in self.posts), default=None)


class PostRow(Base):
    """A content on one platform, with the numbers it got there."""

    __tablename__ = "posts"
    __table_args__ = (UniqueConstraint("content_id", "platform"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    content_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contents.id"))
    platform: Mapped[Platform]
    url: Mapped[str]
    published_on: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # Typed in by hand. They keep growing, so they mean little without the time they were read.
    views: Mapped[int | None]
    likes: Mapped[int | None]
    comments: Mapped[int | None]
    shares: Mapped[int | None]
    saves: Mapped[int | None]
    measured_at: Mapped[datetime | None]


class RunRow(Base):
    """One pass of a content through the pipeline, an experiment with one step, or a plan run.

    "waiting" means a person has to decide, and "paused" that it got as far as it was told to go.
    """

    __tablename__ = "runs"
    __table_args__ = (
        # The order of the history page. The id decides between runs of the same moment.
        Index("ix_runs_created_at_id", "created_at", "id"),
        # A content, an experiment, or the settings of a plan run: a run has exactly one of them.
        CheckConstraint("num_nonnulls(content_id, only_step, settings) = 1", name="runs_kind"),
        CheckConstraint("(only_step IS NULL) = (input IS NULL)", name="runs_experiment"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    content_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contents.id"), index=True)
    # An experiment has no content, but the step it runs and the state it gives to that step.
    only_step: Mapped[str | None]
    input: Mapped[dict[str, Any] | None]
    # A plan run looks for a topic by itself. These are the values it was told to work with.
    settings: Mapped[dict[str, Any] | None]
    # The step after which the run pauses.
    stop_after: Mapped[str | None]
    # The job that is doing the work now, or did it last.
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id"))
    status: Mapped[RunStatus] = mapped_column(default="queued")
    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]

    # Loading must be asked for in the query: async code can't load on first access.
    content: Mapped[ContentRow | None] = relationship(lazy="raise", back_populates="runs")
    steps: Mapped[list["RunStepRow"]] = relationship(lazy="raise", order_by="RunStepRow.started_at")

    @property
    def exercise(self) -> str:
        """Empty for a plan run, and for an experiment with a step that doesn't need to know it."""
        if self.content:
            return self.content.exercise or ""
        given = self.input or {}
        return given.get("exercise") or given.get("plan", {}).get("exercise", "")


class RunStepRow(Base):
    """One execution of a pipeline step. A step that runs again gets a new row."""

    __tablename__ = "run_steps"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    name: Mapped[str]
    status: Mapped[StepStatus] = mapped_column(default="running")
    output: Mapped[dict[str, Any] | None]
    error: Mapped[str | None]
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]


class VideoRow(Base):
    """An edited video. What it looks like is in its revisions."""

    __tablename__ = "videos"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # One video per run, so a step that runs twice can't make a second one.
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id"), unique=True)
    # Goes up with every change, undo and redo included. An edit names the version it was made on.
    version: Mapped[int] = mapped_column(default=1)
    # The revision that is shown now. Undo and redo only move this.
    revision: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class VideoRevisionRow(Base):
    __tablename__ = "video_revisions"

    video_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("videos.id"), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    document: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AssetRow(Base):
    """A file that a video can use. The file itself is on disk."""

    __tablename__ = "assets"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str]
    kind: Mapped[AssetKind]
    content_type: Mapped[str]
    width: Mapped[int | None]
    height: Mapped[int | None]
    duration_seconds: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class GenerationRow(Base):
    """One scene that was ordered from a picture model, and how far it is.

    Each result is paid for, so everything that can be used again after a crash is written down as
    soon as it is known: first the id of the order, then the picture, then its cut-out.
    """

    __tablename__ = "generations"
    __table_args__ = (UniqueConstraint("run_id", "slot"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id"))
    slot: Mapped[str]
    kind: Mapped[AssetKind]
    model: Mapped[str]
    prompt: Mapped[str]
    status: Mapped[GenerationStatus] = mapped_column(default="running")
    error: Mapped[str | None]
    # A video takes minutes. With this id it can be collected later, also by another worker.
    order_id: Mapped[str | None]
    # The picture on its magenta background, and the same without the background.
    source_asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id"))
    asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id"))
    cost_usd: Mapped[float] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RenderRow(Base):
    """One mp4 of a video. It keeps its own copy of the document, which may be edited meanwhile."""

    __tablename__ = "renders"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    video_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("videos.id"), index=True)
    version: Mapped[int]
    document: Mapped[dict[str, Any]]
    status: Mapped[RenderStatus] = mapped_column(default="queued")
    progress: Mapped[float] = mapped_column(default=0.0)
    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]


class LLMCallRow(Base):
    """One call to a language model, kept whether it succeeded or not."""

    __tablename__ = "llm_calls"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    step_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("run_steps.id"), index=True)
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


class FormatRow(Base):
    """A kind of video that is made again and again: what it says, and where each part comes from.

    The JSON follows the models in `formats/schema.py`. A format is always read as a whole.
    """

    __tablename__ = "formats"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str] = mapped_column(server_default="")
    about: Mapped[str] = mapped_column(server_default="")
    topic_shape: Mapped[str]
    style: Mapped[str]
    slots: Mapped[list[dict[str, Any]]]
    searches: Mapped[list[dict[str, Any]]]
    questions: Mapped[list[dict[str, Any]]]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SourceRow(Base):
    """Something other people published: a video, slides, an article, or a paper.

    A paper has no account, hook or numbers, so those stay empty.
    """

    __tablename__ = "sources"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[SourceKind]
    url: Mapped[str] = mapped_column(unique=True)
    # The title, or the caption of a video.
    title: Mapped[str]
    # What is said in a video, written on the slides, or the abstract of a paper.
    text: Mapped[str]
    posted_at: Mapped[datetime | None]
    # Everything that was collected, for what nobody thought of yet. Large, so only on request.
    raw: Mapped[dict[str, Any]] = mapped_column(deferred=True)

    platform: Mapped[Platform | None]
    account: Mapped[str | None] = mapped_column(index=True)
    format_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("formats.id"))
    hook: Mapped[str | None]
    hook_embedding: Mapped[list[float] | None] = mapped_column(
        Vector(EMBEDDING_SIZE), deferred=True
    )
    views: Mapped[int | None]
    likes: Mapped[int | None]
    saves: Mapped[int | None]
    shares: Mapped[int | None]
    comments: Mapped[int | None]
    measured_at: Mapped[datetime | None]

    # When the facts were taken out of it. Some sources have none, so counting them isn't enough.
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class FactRow(Base):
    """One thing a source says, in a sentence that can be understood without the source."""

    __tablename__ = "facts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sources.id"), index=True)
    text: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_SIZE), deferred=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CommentRow(Base):
    """What someone wrote under a source."""

    __tablename__ = "comments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sources.id"), index=True)
    # The id on the platform, so collecting again doesn't add it twice.
    external_id: Mapped[str] = mapped_column(unique=True)
    text: Mapped[str]
    likes: Mapped[int]
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_SIZE), deferred=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PlanRow(Base):
    """A plan a person approved. How it came about is in the steps of its run."""

    __tablename__ = "plans"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # One plan per run and per content, so a step that runs twice can't save a second one.
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id"), unique=True)
    content_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contents.id"), unique=True)
    format_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("formats.id"))
    topic: Mapped[str]
    # The lines in order, each with the materials it was made from.
    script: Mapped[list[dict[str, Any]]]
    # Why this topic: the answer to each question of the format.
    reasons: Mapped[list[dict[str, Any]]]
    is_exploration: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    content: Mapped[ContentRow] = relationship(lazy="raise", back_populates="plan")
