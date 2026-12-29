import uuid
from collections import defaultdict
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from langgraph.graph import END, START
from pydantic import BaseModel, Field
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import InstrumentedAttribute, selectinload

from app.db import SessionDep
from app.pipeline import runs
from app.pipeline.graph import build_graph
from app.planning.schema import Exercise, Plan, StuckPoint, Violation
from app.tables import ContentRow, LLMCallRow, RunRow, RunStatus, RunStepRow, StepStatus

router = APIRouter(prefix="/runs", tags=["pipeline"])


class NewRun(BaseModel):
    exercise: Exercise


class Decision(BaseModel):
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


@router.post("", status_code=201)
async def create_run(body: NewRun, session: SessionDep) -> RunSummary:
    content = ContentRow(id=uuid.uuid4(), exercise=body.exercise)
    session.add(content)
    run = await runs.start(session, content)
    await session.commit()
    return summarize(await load_run(session, run.id))


@router.get("")
async def list_runs(
    session: SessionDep,
    exercise: Annotated[str, Query(max_length=60)] = "",
    status: RunStatus | None = None,
    before: Annotated[uuid.UUID | None, Query(description="The last run already seen")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[RunRecord]:
    """The runs, newest first. Ask again with the id of the last one to get the next page."""
    newest_first = (RunRow.created_at.desc(), RunRow.id.desc())
    query = select(RunRow).options(selectinload(RunRow.content)).order_by(*newest_first)
    if exercise:
        matching = RunRow.content.has(ContentRow.exercise.icontains(exercise, autoescape=True))
        query = query.where(matching)
    if status:
        query = query.where(RunRow.status == status)
    if before:
        # Start from a row, not from a count: new runs at the top don't shift the next page.
        last_seen = select(RunRow.created_at, RunRow.id).where(RunRow.id == before)
        query = query.where(tuple_(RunRow.created_at, RunRow.id) < last_seen.scalar_subquery())
    runs = list(await session.scalars(query.limit(limit)))
    model_use = await load_model_use(session, RunStepRow.run_id, [run.id for run in runs])
    return [RunRecord(**summarize(run).model_dump(), model_use=model_use[run.id]) for run in runs]


@router.get("/graph")
async def read_graph() -> PipelineGraph:
    """The steps in order, taken from the graph the worker runs so the picture is never stale."""
    graph = build_graph().get_graph()
    steps = [name for name in graph.nodes if name not in (START, END)]
    return PipelineGraph(
        steps=steps,
        edges=[
            GraphEdge(source=edge.source, target=edge.target)
            for edge in graph.edges
            if edge.source in steps and edge.target in steps
        ],
    )


@router.get("/{id}")
async def read_run(id: uuid.UUID, session: SessionDep) -> RunDetail:
    run = await load_run(session, id)
    results = latest_results(run.steps)
    model_use = await load_model_use(session, RunStepRow.id, [step.id for step in run.steps])
    return RunDetail(
        **summarize(run).model_dump(),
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


@router.get("/{id}/steps/{step_id}")
async def read_step(id: uuid.UUID, step_id: uuid.UUID, session: SessionDep) -> StepDetail:
    step = await session.scalar(
        select(RunStepRow).where(RunStepRow.id == step_id, RunStepRow.run_id == id)
    )
    if step is None:
        raise HTTPException(status_code=404, detail="단계를 찾을 수 없습니다")
    calls = await session.scalars(
        select(LLMCallRow).where(LLMCallRow.step_id == step_id).order_by(LLMCallRow.created_at)
    )
    return StepDetail(
        id=step.id,
        output=step.output,
        llm_calls=[LLMCallView.model_validate(call, from_attributes=True) for call in calls],
    )


@router.post("/{id}/decision", status_code=202)
async def decide(id: uuid.UUID, decision: Decision, session: SessionDep) -> None:
    await load_run(session, id)
    if not await runs.submit_decision(session, id, decision.model_dump()):
        raise HTTPException(status_code=409, detail="승인을 기다리는 실행이 아닙니다")
    await session.commit()


@router.post("/{id}/retry", status_code=202)
async def retry(id: uuid.UUID, session: SessionDep) -> None:
    await load_run(session, id)
    if not await runs.retry(session, id):
        raise HTTPException(status_code=409, detail="멈춘 실행만 다시 시작할 수 있습니다")
    await session.commit()


@router.post("/{id}/cancel", status_code=202)
async def cancel(id: uuid.UUID, session: SessionDep) -> None:
    await load_run(session, id)
    if not await runs.cancel(session, id):
        raise HTTPException(status_code=409, detail="이미 끝난 실행입니다")
    await session.commit()


async def load_run(session: SessionDep, id: uuid.UUID) -> RunRow:
    run = await session.scalar(
        select(RunRow)
        .where(RunRow.id == id)
        .options(selectinload(RunRow.content), selectinload(RunRow.steps))
    )
    if run is None:
        raise HTTPException(status_code=404, detail="실행을 찾을 수 없습니다")
    return run


async def load_model_use(
    session: SessionDep, owner: InstrumentedAttribute[uuid.UUID], ids: list[uuid.UUID]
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


def latest_results(steps: list[RunStepRow]) -> dict[str, Any]:
    """Put the outputs of the steps together. A later step replaces what an earlier one gave."""
    results: dict[str, Any] = {}
    for step in steps:
        results |= step.output or {}
    return results


def summarize(run: RunRow) -> RunSummary:
    return RunSummary(
        id=run.id,
        exercise=run.content.exercise,
        status=run.status,
        error=run.error,
        created_at=run.created_at,
        finished_at=run.finished_at,
    )
