"""What the API shows about a run, put together from the rows of its steps and model calls."""

import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.planning.schema import Plan, StuckPoint, Violation
from app.tables import LLMCallRow, RunRow, RunStatus, RunStepRow, StepStatus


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
    source: str
    target: str


class PipelineGraph(BaseModel):
    steps: list[str]
    edges: list[GraphEdge]


class RunDetail(RunSummary):
    steps: list[StepView]
    stuck_points: list[StuckPoint]
    chosen: int | None
    plan: Plan | None
    violations: list[Violation]
    video_id: uuid.UUID | None


def summary(run: RunRow) -> RunSummary:
    return RunSummary(
        id=run.id,
        exercise=run.content.exercise,
        status=run.status,
        error=run.error,
        created_at=run.created_at,
        finished_at=run.finished_at,
    )


async def records(session: AsyncSession, runs: list[RunRow]) -> list[RunRecord]:
    model_use = await load_model_use(session, RunStepRow.run_id, [run.id for run in runs])
    return [RunRecord(**summary(run).model_dump(), model_use=model_use[run.id]) for run in runs]


async def detail(session: AsyncSession, run: RunRow) -> RunDetail:
    results = latest_results(run.steps)
    model_use = await load_model_use(session, RunStepRow.id, [step.id for step in run.steps])
    return RunDetail(
        **summary(run).model_dump(),
        steps=[
            StepView(
                id=step.id,
                name=step.name,
                status=step.status,
                error=step.error,
                started_at=step.started_at,
                finished_at=step.finished_at,
                model_use=model_use[step.id],
            )
            for step in run.steps
        ],
        stuck_points=results.get("stuck_points", []),
        chosen=results.get("chosen"),
        plan=results.get("plan"),
        violations=results.get("violations", []),
        video_id=results.get("video_id"),
    )


def latest_results(steps: list[RunStepRow]) -> dict[str, Any]:
    """Put the outputs of the steps together. A later step replaces what an earlier one gave."""
    results: dict[str, Any] = {}
    for step in steps:
        results |= step.output or {}
    return results


async def load_model_use(
    session: AsyncSession, owner: InstrumentedAttribute[uuid.UUID], ids: list[uuid.UUID]
) -> dict[uuid.UUID, ModelUse]:
    """Add up the model calls per step or per run, in one query for all of them."""
    rows = await session.execute(
        select(
            owner.label("owner"),
            func.count().label("calls"),
            func.sum(LLMCallRow.input_tokens).label("input_tokens"),
            func.sum(LLMCallRow.cached_tokens).label("cached_tokens"),
            func.sum(LLMCallRow.output_tokens).label("output_tokens"),
            func.sum(LLMCallRow.duration_ms).label("duration_ms"),
        )
        .join(RunStepRow, RunStepRow.id == LLMCallRow.step_id)
        .where(owner.in_(ids))
        .group_by(owner)
    )
    use: dict[uuid.UUID, ModelUse] = defaultdict(ModelUse)
    for row in rows:
        use[row.owner] = ModelUse.model_validate(row, from_attributes=True)
    return use
