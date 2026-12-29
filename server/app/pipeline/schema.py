"""What the API takes and says about a run."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.contents.schema import Post
from app.pipeline.state import StepName
from app.planning.schema import Exercise, Plan, Slot, StuckPoint, Violation
from app.production.narration import Narration
from app.production.shots import Shot
from app.tables import AssetKind, GenerationStatus, RenderStatus, RunStatus, StepStatus


class NewRun(BaseModel):
    exercise: Exercise
    # Pause after this step, before the later ones cost anything.
    stop_after: StepName | None = None


class Until(BaseModel):
    step: StepName | None = Field(description="The step after which to pause. None: go to the end")


class Decision(BaseModel):
    # The waiting step whose plan was on the screen. A newer plan needs a decision of its own.
    step_id: uuid.UUID
    approved: bool
    # Both are used only when the plan is sent back.
    chosen: int = Field(default=0, ge=0, le=2)
    feedback: str | None = Field(default=None, max_length=2000)


class RunSummary(BaseModel):
    id: uuid.UUID
    exercise: str
    status: RunStatus
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class ModelUse(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0


class RunRecord(RunSummary):
    model_use: ModelUse


class StepView(BaseModel):
    id: uuid.UUID
    name: str
    status: StepStatus
    error: str | None
    started_at: datetime
    finished_at: datetime | None
    model_use: ModelUse


class LLMCallView(BaseModel):
    id: uuid.UUID
    model: str
    system: str
    prompt: str
    output: dict[str, Any] | None
    error: str | None
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    cost_usd: float
    duration_ms: int


class StepDetail(BaseModel):
    id: uuid.UUID
    output: dict[str, Any] | None
    llm_calls: list[LLMCallView]


class GraphEdge(BaseModel):
    source: StepName
    target: StepName


class PipelineGraph(BaseModel):
    steps: list[StepName]
    edges: list[GraphEdge]


class RenderSummary(BaseModel):
    id: uuid.UUID
    status: RenderStatus
    progress: float


class SceneView(BaseModel):
    """How far the picture or video of one scene is."""

    slot: Slot
    kind: AssetKind
    status: GenerationStatus
    error: str | None
    asset_id: uuid.UUID | None
    cost_usd: float


class RunDetail(RunSummary):
    # None for an experiment, which has an `only_step` instead.
    content_id: uuid.UUID | None
    only_step: StepName | None
    stop_after: StepName | None
    posts: list[Post]
    steps: list[StepView]
    stuck_points: list[StuckPoint]
    chosen: int | None
    plan: Plan | None
    violations: list[Violation]
    narration: Narration | None
    shots: dict[Slot, Shot]
    scenes: list[SceneView]
    # The file of each scene once all are made, the two closing ones included.
    assets: dict[Slot, uuid.UUID | None]
    video_id: uuid.UUID | None
    newest_render: RenderSummary | None
    # The newest mp4 that can be played, which stays when a later render fails.
    finished_render_id: uuid.UUID | None


class NewExperiment(BaseModel):
    step: StepName
    input: dict[str, Any]
    # The run or experiment the input was taken from. What else is known there goes along, so the
    # result can be handed to the next step.
    run_id: uuid.UUID | None = None


class Experiment(RunDetail):
    input: dict[str, Any]


class StepFormat(BaseModel):
    name: StepName
    input_schema: dict[str, Any]


class BoardSummary(BaseModel):
    """How many contents are where. Every content is counted once, by its newest run."""

    making: int
    waiting: int
    # Paused, failed or cancelled. None of these goes on by itself.
    stopped: int
    ready: int
    published: int


class Board(BaseModel):
    summary: BoardSummary
    runs: list[RunDetail]
