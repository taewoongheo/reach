"""Plan runs for the dashboard. Retrying and cancelling one works as for any other run."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from app.db import SessionDep
from app.engine.runs import store as runs
from app.engine.runs.views import NEWEST_FIRST
from app.planning.draft.api import views
from app.planning.draft.api.schema import PlanDecision, PlanOptions, PlanRun, PlanRunDetail
from app.planning.draft.settings import PlanSettings
from app.planning.formats import store as formats
from app.tables import RunRow

router = APIRouter(prefix="/plans", tags=["plans"])


@router.get("/options")
async def read_options(session: SessionDep) -> PlanOptions:
    known = await formats.load_all(session)
    if not known:
        raise HTTPException(status_code=409, detail="저장된 포맷이 없습니다")
    return PlanOptions(defaults=PlanSettings(), format=next(iter(known.values())))


@router.post("", status_code=201)
async def create_plan_run(body: PlanSettings, session: SessionDep) -> PlanRunDetail:
    run = await runs.start_plan_run(session, body.model_dump(mode="json"))
    await session.commit()
    return await views.detail(session, await load_plan_run(session, run.id))


@router.get("")
async def list_plan_runs(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 50
) -> list[PlanRun]:
    """The newest first, and behind them all older ones that still wait for a decision."""
    plan_runs = select(RunRow).where(RunRow.settings.is_not(None)).order_by(*NEWEST_FIRST)
    newest = plan_runs.with_only_columns(RunRow.id).limit(limit)
    shown = plan_runs.where(or_(RunRow.id.in_(newest), RunRow.status == "waiting"))
    return await views.summaries(session, list(await session.scalars(shown)))


@router.get("/{id}")
async def read_plan_run(id: uuid.UUID, session: SessionDep) -> PlanRunDetail:
    return await views.detail(session, await load_plan_run(session, id))


@router.post("/{id}/decision", status_code=202)
async def decide_on_script(id: uuid.UUID, decision: PlanDecision, session: SessionDep) -> None:
    await load_plan_run(session, id)
    if not await runs.submit_decision(session, id, decision.model_dump(mode="json")):
        raise HTTPException(status_code=409, detail="이미 결정했거나, 그사이 대본이 바뀌었습니다")
    await session.commit()


async def load_plan_run(session: SessionDep, id: uuid.UUID) -> RunRow:
    query = select(RunRow).where(RunRow.id == id, RunRow.settings.is_not(None))
    run = await session.scalar(query.options(selectinload(RunRow.steps)))
    if run is None:
        raise HTTPException(status_code=404, detail="기획을 찾을 수 없습니다")
    return run
