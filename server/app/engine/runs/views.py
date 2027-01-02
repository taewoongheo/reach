"""What the API shows about the steps of any run, whatever it makes."""

import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.tables import LLMCallRow, RunRow, RunStepRow, StepStatus

# The id settles the order of runs that were started at the same moment.
NEWEST_FIRST = (RunRow.created_at.desc(), RunRow.id.desc())


class ModelUse(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0


class StepView(BaseModel):
    id: uuid.UUID
    name: str
    status: StepStatus
    error: str | None
    started_at: datetime
    finished_at: datetime | None
    model_use: ModelUse


async def step_views(session: AsyncSession, steps: list[RunStepRow]) -> list[StepView]:
    model_use = await load_model_use(session, RunStepRow.id, [step.id for step in steps])
    return [
        StepView(
            id=step.id,
            name=step.name,
            status=step.status,
            error=step.error,
            started_at=step.started_at,
            finished_at=step.finished_at,
            model_use=model_use[step.id],
        )
        for step in steps
    ]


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
