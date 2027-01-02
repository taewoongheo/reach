"""Puts together what the API shows about runs, from the rows of their steps and model calls."""

import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.engine.runs.views import StepView, latest_results, load_model_use, step_views
from app.making.pipeline.api.schema import (
    BoardSummary,
    Experiment,
    RenderSummary,
    RunDetail,
    RunRecord,
    RunSummary,
    SceneView,
)
from app.making.pipeline.state import StepName
from app.making.pipeline.steps import STEPS
from app.tables import (
    ContentRow,
    GenerationRow,
    PostRow,
    RenderRow,
    RunRow,
    RunStepRow,
    VideoRow,
)

# What `detail` reads from a run. Async code must load it together with the run.
EVERYTHING = (
    selectinload(RunRow.content).selectinload(ContentRow.posts),
    selectinload(RunRow.steps),
)


def summary(run: RunRow) -> RunSummary:
    return RunSummary(
        id=run.id,
        exercise=run.exercise,
        status=run.status,
        error=run.error,
        created_at=run.created_at,
        finished_at=run.finished_at,
    )


async def records(session: AsyncSession, runs: list[RunRow]) -> list[RunRecord]:
    model_use = await load_model_use(session, RunStepRow.run_id, [run.id for run in runs])
    return [RunRecord(**summary(run).model_dump(), model_use=model_use[run.id]) for run in runs]


async def details(session: AsyncSession, runs: list[RunRow]) -> list[RunDetail]:
    """Everything about many runs, with the same few queries however many there are."""
    run_ids = [run.id for run in runs]
    every_step = [step for run in runs for step in run.steps]
    steps = {step.id: step for step in await step_views(session, every_step)}
    scenes = await load_scenes(session, run_ids)
    renders = await load_renders(session, run_ids)
    return [
        detail(run, [steps[step.id] for step in run.steps], scenes[run.id], renders[run.id])
        for run in runs
    ]


async def experiments(session: AsyncSession, runs: list[RunRow]) -> list[Experiment]:
    shown = []
    for run, view in zip(runs, await details(session, runs), strict=True):
        assert run.only_step and run.input is not None  # the table has both or neither
        needed = STEPS[run.only_step].input
        given = needed.arrange(needed.pick(run.input))
        shown.append(Experiment(**dict(view), input=given))
    return shown


def detail(
    run: RunRow,
    steps: list[StepView],
    scenes: list[SceneView],
    renders: list[RenderSummary],
) -> RunDetail:
    """The steps, scenes and renders are the ones of this run, the renders newest first."""
    results = latest_results(run.steps)
    return RunDetail.model_validate(
        summary(run).model_dump()
        | dict(
            content_id=run.content_id,
            only_step=run.only_step,
            stop_after=run.stop_after,
            posts=run.content.posts if run.content else [],
            steps=steps,
            stuck_points=results.get("stuck_points", []),
            chosen=results.get("chosen"),
            plan=results.get("plan"),
            violations=results.get("violations", []),
            narration=results.get("narration"),
            shots=results.get("shots", {}),
            scenes=scenes,
            assets=results.get("assets", {}),
            video_id=results.get("video_id"),
            newest_render=renders[0] if renders else None,
            finished_render_id=next((r.id for r in renders if r.status == "succeeded"), None),
        )
    )


async def count_contents(session: AsyncSession, unpublished: Select) -> BoardSummary:
    """`unpublished` selects the newest run of each content that is not posted anywhere."""
    statuses = unpublished.with_only_columns(RunRow.status, func.count()).group_by(RunRow.status)
    count = {status: number for status, number in await session.execute(statuses)}
    published = await session.scalars(select(func.count(PostRow.content_id.distinct())))
    return BoardSummary(
        making=count.get("queued", 0) + count.get("running", 0),
        waiting=count.get("waiting", 0),
        stopped=sum(count.get(status, 0) for status in ("paused", "failed", "cancelled")),
        ready=count.get("succeeded", 0),
        published=published.one(),
    )


def newest_unpublished_runs() -> Select[RunRow]:
    """The newest run of each content that is not posted anywhere yet."""
    newest = (
        select(RunRow.id)
        .ext(distinct_on(RunRow.content_id))
        .order_by(RunRow.content_id, RunRow.created_at.desc(), RunRow.id.desc())
    )
    unpublished = RunRow.content.has(~ContentRow.posts.any())
    return select(RunRow).where(RunRow.id.in_(newest), unpublished)


def state_before(run: RunRow, step: StepName) -> dict[str, Any]:
    """What the pipeline knew when the step last began, or knows now if it hasn't yet."""
    earlier = run.steps
    for index, execution in enumerate(run.steps):
        if execution.name == step:
            earlier = run.steps[:index]
    given = {"exercise": run.exercise} if run.content else run.input or {}
    return given | latest_results(earlier)


async def load_scenes(
    session: AsyncSession, run_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[SceneView]]:
    rows = await session.scalars(select(GenerationRow).where(GenerationRow.run_id.in_(run_ids)))
    scenes: dict[uuid.UUID, list[SceneView]] = defaultdict(list)
    for row in rows:
        scenes[row.run_id].append(SceneView.model_validate(row, from_attributes=True))
    return scenes


async def load_renders(
    session: AsyncSession, run_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[RenderSummary]]:
    """The renders of each run, newest first. Without their documents, which are large."""
    rows = await session.execute(
        select(VideoRow.run_id, RenderRow.id, RenderRow.status, RenderRow.progress)
        .join(VideoRow, VideoRow.id == RenderRow.video_id)
        .where(VideoRow.run_id.in_(run_ids))
        .order_by(RenderRow.created_at.desc())
    )
    renders: dict[uuid.UUID, list[RenderSummary]] = defaultdict(list)
    for row in rows:
        renders[row.run_id].append(RenderSummary.model_validate(row, from_attributes=True))
    return renders
