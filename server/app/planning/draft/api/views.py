"""Puts together what the API shows about plan runs, from the rows of their steps."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.runs.views import latest_results, step_views
from app.planning.draft.api.schema import PlanRun, PlanRunDetail
from app.planning.draft.settings import PlanSettings
from app.planning.draft.state import PlanStepName
from app.tables import RunRow, RunStepRow


async def summaries(session: AsyncSession, runs: list[RunRow]) -> list[PlanRun]:
    """Without the other results, because the evidence alone is hundreds of texts per run."""
    run_ids = [run.id for run in runs]
    topics = await _newest_result(session, run_ids, "pick_topic", "topic", "topic")
    explores = await _newest_result(session, run_ids, "draw_materials", "is_exploration")
    return [_summary(run, topics.get(run.id), explores.get(run.id)) for run in runs]


async def detail(session: AsyncSession, run: RunRow) -> PlanRunDetail:
    results = latest_results(run.steps)
    topic = results.get("topic", {}).get("topic")
    return PlanRunDetail(
        **_summary(run, topic, results.get("is_exploration")).model_dump(),
        settings=PlanSettings.model_validate(run.settings),
        steps=await step_views(session, run.steps),
        format=results.get("format"),
        materials=results.get("materials", []),
        judged=results.get("judged", []),
        tried=results.get("tried", []),
        queries=results.get("queries", {}),
        evidence=results.get("evidence", []),
        # A new topic empties the script until it is written.
        script=results.get("script") or [],
        labels=results.get("labels", {}),
        problem=results.get("problem"),
        content_id=results.get("content_id"),
    )


def _summary(run: RunRow, topic: str | None, is_exploration: bool | None) -> PlanRun:
    return PlanRun(
        id=run.id,
        status=run.status,
        error=run.error,
        created_at=run.created_at,
        finished_at=run.finished_at,
        topic=topic,
        is_exploration=is_exploration,
    )


async def _newest_result(
    session: AsyncSession, run_ids: list[uuid.UUID], step: PlanStepName, *path: str
) -> dict[uuid.UUID, Any]:
    """One value of what a step last gave, by run. A run that wasn't there yet is left out."""
    rows = await session.execute(
        select(RunStepRow.run_id, RunStepRow.output[path])
        .ext(distinct_on(RunStepRow.run_id))
        .where(
            RunStepRow.run_id.in_(run_ids),
            RunStepRow.name == step,
            RunStepRow.status == "succeeded",
        )
        .order_by(RunStepRow.run_id, RunStepRow.started_at.desc())
    )
    return {run_id: value for run_id, value in rows}
