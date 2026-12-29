import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.db import SessionDep
from app.pipeline import runs
from app.planning.schema import Plan, StuckPoint, Violation
from app.tables import ContentRow, LLMCallRow, RunRow, RunStatus, RunStepRow, StepStatus

router = APIRouter(prefix="/runs", tags=["pipeline"])


class NewRun(BaseModel):
    exercise: str = Field(min_length=1, max_length=60, pattern=r"^[A-Za-z][A-Za-z -]*$")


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


class StepView(BaseModel):
    id: uuid.UUID
    name: str
    status: StepStatus
    error: str | None
    started_at: datetime
    finished_at: datetime | None
    model_use: ModelUse


class RunDetail(RunSummary):
    steps: list[StepView]
    stuck_points: list[StuckPoint]
    chosen: int | None
    plan: Plan | None
    violations: list[Violation]


@router.post("", status_code=201)
async def create_run(body: NewRun, session: SessionDep) -> RunSummary:
    content = ContentRow(id=uuid.uuid4(), exercise=body.exercise.strip().lower())
    session.add(content)
    run = await runs.start(session, content)
    await session.commit()
    return summarize(await load_run(session, run.id))


@router.get("")
async def list_runs(session: SessionDep) -> list[RunSummary]:
    rows = await session.scalars(
        select(RunRow)
        .options(selectinload(RunRow.content))
        .order_by(RunRow.created_at.desc())
        .limit(50)
    )
    return [summarize(run) for run in rows]


@router.get("/{id}")
async def read_run(id: uuid.UUID, session: SessionDep) -> RunDetail:
    run = await load_run(session, id)
    results = latest_results(run.steps)
    model_use = await load_model_use(session, run.steps)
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


async def load_model_use(session: SessionDep, steps: list[RunStepRow]) -> dict[uuid.UUID, ModelUse]:
    rows = await session.execute(
        select(
            LLMCallRow.step_id,
            func.count(),
            func.sum(LLMCallRow.input_tokens),
            func.sum(LLMCallRow.cached_tokens),
            func.sum(LLMCallRow.output_tokens),
        )
        .where(LLMCallRow.step_id.in_([step.id for step in steps]))
        .group_by(LLMCallRow.step_id)
    )
    use: dict[uuid.UUID, ModelUse] = defaultdict(ModelUse)
    for step_id, calls, input_tokens, cached_tokens, output_tokens in rows:
        use[step_id] = ModelUse(
            calls=calls,
            input_tokens=input_tokens,
            cached_tokens=cached_tokens,
            output_tokens=output_tokens,
        )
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
