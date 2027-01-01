import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from langgraph.graph import END, START
from sqlalchemy import select, tuple_
from sqlalchemy.orm import selectinload

from app.db import SessionDep
from app.pipeline import runs, views
from app.pipeline.graph import build_graph
from app.pipeline.schema import (
    Board,
    Decision,
    GraphEdge,
    LLMCallView,
    NewRun,
    PipelineGraph,
    RunDetail,
    RunRecord,
    RunSummary,
    StepDetail,
    Until,
)
from app.tables import ContentRow, LLMCallRow, RunRow, RunStatus, RunStepRow

router = APIRouter(prefix="/runs", tags=["pipeline"])

# The id settles the order of runs that were started at the same moment.
NEWEST_FIRST = (RunRow.created_at.desc(), RunRow.id.desc())


@router.post("", status_code=201)
async def create_run(body: NewRun, session: SessionDep) -> RunSummary:
    content = ContentRow(id=uuid.uuid4(), exercise=body.exercise)
    session.add(content)
    run = await runs.start(session, content, body.stop_after)
    await session.commit()
    return views.summary(await load_run(session, run.id))


@router.get("")
async def list_runs(
    session: SessionDep,
    exercise: Annotated[str, Query(max_length=60)] = "",
    status: RunStatus | None = None,
    before: Annotated[uuid.UUID | None, Query(description="The last run already seen")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[RunRecord]:
    """The runs, newest first. Ask again with the id of the last one to get the next page."""
    query = (
        select(RunRow)
        .where(RunRow.content_id.is_not(None))  # not the experiments
        .options(selectinload(RunRow.content))
        .order_by(*NEWEST_FIRST)
    )
    if exercise:
        matching = RunRow.content.has(ContentRow.exercise.icontains(exercise, autoescape=True))
        query = query.where(matching)
    if status:
        query = query.where(RunRow.status == status)
    if before:
        # Start from a row, not from a count: new runs at the top don't shift the next page.
        last_seen = select(RunRow.created_at, RunRow.id).where(RunRow.id == before)
        query = query.where(tuple_(RunRow.created_at, RunRow.id) < last_seen.scalar_subquery())
    page = await session.scalars(query.limit(limit))
    return await views.records(session, list(page))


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


@router.get("/board")
async def read_board(session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 30) -> Board:
    """Every content in production, for the canvas that shows them together. Newest first."""
    unpublished = views.newest_unpublished_runs()
    rows = await session.scalars(
        unpublished.options(*views.EVERYTHING).order_by(*NEWEST_FIRST).limit(limit)
    )
    return Board(
        summary=await views.count_contents(session, unpublished),
        runs=await views.details(session, list(rows)),
    )


@router.get("/{id}")
async def read_run(id: uuid.UUID, session: SessionDep) -> RunDetail:
    [run] = await views.details(session, [await load_run(session, id)])
    return run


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
    run = await load_run(session, id)
    if run.settings is not None:
        raise HTTPException(status_code=409, detail="기획 루프는 기획 화면에서 결정합니다")
    if not await runs.submit_decision(session, id, decision.model_dump(mode="json")):
        detail = "이미 결정했거나, 그사이 기획이 바뀌었습니다"
        raise HTTPException(status_code=409, detail=detail)
    await session.commit()


@router.post("/{id}/go", status_code=202)
async def go(id: uuid.UUID, until: Until, session: SessionDep) -> None:
    """Set how far the run may go. One that is paused, failed or cancelled goes on."""
    await load_run(session, id)
    if not await runs.go_until(session, id, until.step):
        raise HTTPException(status_code=409, detail="이미 끝난 실행이거나 방금 끝난 단계입니다")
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
    run = await session.scalar(select(RunRow).where(RunRow.id == id).options(*views.EVERYTHING))
    if run is None:
        raise HTTPException(status_code=404, detail="실행을 찾을 수 없습니다")
    return run
