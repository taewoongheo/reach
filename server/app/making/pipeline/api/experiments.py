"""Trying one step alone, with an input that a person gives.

An experiment is a run without a content. The worker does its step outside the graph, and records
it like any other, so the results and the costs can be looked at in the same way.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy import select

from app.db import SessionDep
from app.engine.runs import store as runs
from app.engine.runs.views import NEWEST_FIRST
from app.making.pipeline.api import views
from app.making.pipeline.api.routes import load_run
from app.making.pipeline.api.schema import Experiment, NewExperiment, StepFormat
from app.making.pipeline.state import StepName
from app.making.pipeline.steps import STEPS
from app.tables import RunRow

router = APIRouter(prefix="/experiments", tags=["experiments"])

# Alone these two show nothing new. One only asks a person, and the other is a button in the editor.
NOT_ALONE: set[StepName] = {"approve_plan", "render_video"}


@router.get("/steps")
async def list_steps() -> list[StepFormat]:
    """The steps that can be tried, and what their input has to look like."""
    return [
        StepFormat.model_validate({"name": name, "input_schema": step.input.model_json_schema()})
        for name, step in STEPS.items()
        if name not in NOT_ALONE
    ]


@router.get("/input")
async def read_input(step: StepName, run_id: uuid.UUID, session: SessionDep) -> dict[str, Any]:
    """What a step was given when it last ran in this run, or as much of it as there is by now."""
    run = await load_run(session, run_id)
    needed = STEPS[step].input
    return needed.arrange(needed.pick(views.state_before(run, step)))


@router.post("", status_code=201)
async def create_experiment(body: NewExperiment, session: SessionDep) -> Experiment:
    if body.step in NOT_ALONE:
        raise HTTPException(status_code=422, detail="혼자 실행해 볼 수 없는 단계입니다")
    needed = STEPS[body.step].input
    try:
        given = needed.model_validate(body.input)
    except ValidationError as error:
        raise HTTPException(status_code=422, detail=describe(error)) from error
    known = {}
    if body.run_id:
        known = views.state_before(await load_run(session, body.run_id), body.step)
    # A value that was left out of the input on purpose must not come back.
    others = {name: known[name] for name in known.keys() - needed.model_fields.keys()}
    state = others | given.model_dump(mode="json")
    run = await runs.start_experiment(session, body.step, state)
    await session.commit()
    [experiment] = await views.experiments(session, [await load_run(session, run.id)])
    return experiment


@router.get("")
async def list_experiments(
    session: SessionDep,
    step: StepName,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[Experiment]:
    """The experiments with one step, newest first."""
    rows = await session.scalars(
        select(RunRow)
        .where(RunRow.only_step == step)
        .options(*views.EVERYTHING)
        .order_by(*NEWEST_FIRST)
        .limit(limit)
    )
    return await views.experiments(session, list(rows))


def describe(error: ValidationError) -> str:
    """One line for each problem, such as "plan.scenes.0.slot: Field required"."""
    lines = []
    for problem in error.errors():
        place = ".".join(map(str, problem["loc"]))
        message = problem["msg"].removeprefix("Value error, ")
        lines.append(f"{place}: {message}" if place else message)
    return "\n".join(lines)
