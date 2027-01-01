"""What happened in each run, for people to see.

LangGraph keeps its own checkpoints to continue from. These rows are the readable side: which step
is running, what it gave, and what a person decided.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Self

from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal
from app.jobs import queue
from app.pipeline.state import StepName
from app.tables import ContentRow, RunRow, RunStatus, RunStepRow, StepStatus

JOB_KIND = "pipeline.run"

ACTIVE: tuple[RunStatus, ...] = ("queued", "running", "waiting", "paused")
UNFINISHED: tuple[StepStatus, ...] = ("running", "waiting")


@dataclass(frozen=True)
class RunJob:
    """What the queue carries for a run."""

    id: uuid.UUID
    run_id: uuid.UUID
    decision: dict[str, Any] | None

    def to_payload(self) -> dict[str, Any]:
        return {"job_id": str(self.id), "run_id": str(self.run_id), "decision": self.decision}

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> Self:
        return cls(
            id=uuid.UUID(payload["job_id"]),
            run_id=uuid.UUID(payload["run_id"]),
            decision=payload["decision"],
        )


async def start(
    session: AsyncSession, content: ContentRow, stop_after: StepName | None = None
) -> RunRow:
    run = RunRow(id=uuid.uuid4(), content_id=content.id, stop_after=stop_after)
    session.add(run)
    await _enqueue(session, run.id)
    return run


async def start_experiment(session: AsyncSession, step: StepName, state: dict[str, Any]) -> RunRow:
    """Run one step alone. `state` must already have what the step needs."""
    run = RunRow(id=uuid.uuid4(), only_step=step, input=state)
    session.add(run)
    await _enqueue(session, run.id)
    return run


async def start_plan_loop(session: AsyncSession, settings: dict[str, Any]) -> RunRow:
    """Look for a topic and write a script about it. It becomes a content once it is approved."""
    run = RunRow(id=uuid.uuid4(), settings=settings)
    session.add(run)
    await _enqueue(session, run.id)
    return run


async def exist_for(
    session: AsyncSession, content_id: uuid.UUID, statuses: Collection[RunStatus] | None = None
) -> bool:
    query = select(RunRow.id).where(RunRow.content_id == content_id)
    if statuses is not None:
        query = query.where(RunRow.status.in_(statuses))
    return await session.scalar(query.limit(1)) is not None


async def submit_decision(
    session: AsyncSession, run_id: uuid.UUID, decision: dict[str, Any]
) -> bool:
    """Continue a waiting run.

    Return False when it isn't waiting, such as on a second click, or waits for a decision about
    another step. The caller must not commit then.
    """
    if not await _move(session, run_id, from_statuses=("waiting",), to="queued"):
        return False
    waiting_step = await session.scalar(
        select(RunStepRow.id).where(RunStepRow.run_id == run_id, RunStepRow.status == "waiting")
    )
    if str(waiting_step) != decision["step_id"]:
        return False
    await _enqueue(session, run_id, decision)
    return True


async def go_until(session: AsyncSession, run_id: uuid.UUID, step: StepName | None) -> bool:
    """Say after which step the run pauses, or None for not at all. A run that stopped goes on.

    Return False when it is over, when the step is the one it just finished, or when it is an
    experiment or a plan loop. Those can't be paused.
    """
    run = await session.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
    if run is None or run.content_id is None or run.status == "succeeded":
        return False
    if step is not None and step == await session.scalar(_last_finished_step(run_id)):
        return False
    run.stop_after = step
    if await _move(session, run_id, from_statuses=("paused", "failed", "cancelled"), to="queued"):
        await _enqueue(session, run_id)
    return True


async def has_to_pause(run_id: uuid.UUID) -> bool:
    """Whether the step after which a person wants to look is the last one that finished."""
    async with SessionLocal() as session:
        stop_after = await session.scalar(select(RunRow.stop_after).where(RunRow.id == run_id))
        return stop_after is not None and stop_after == await session.scalar(
            _last_finished_step(run_id)
        )


async def retry(session: AsyncSession, run_id: uuid.UUID) -> bool:
    """Continue a stopped run from the step where it stopped."""
    if not await _move(session, run_id, from_statuses=("failed", "cancelled"), to="queued"):
        return False
    await _enqueue(session, run_id)
    return True


async def cancel(session: AsyncSession, run_id: uuid.UUID) -> bool:
    run = await session.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
    if run is None or run.status not in ACTIVE:
        return False
    nobody_is_working = run.status in ("waiting", "paused") or await queue.cancel(
        session, run.job_id
    )
    if nobody_is_working:
        await _settle(session, run_id, "cancelled")
    return True


async def mark(job: RunJob, status: RunStatus, error: str | None = None) -> None:
    """Record where the work on a run ended up, including the step it was in.

    A job that was slow to end changes nothing once the run has a newer job.
    """
    async with SessionLocal() as session:
        current = select(RunRow).where(RunRow.id == job.run_id, RunRow.job_id == job.id)
        if await session.scalar(current.with_for_update()):
            await _settle(session, job.run_id, status, error)
            await session.commit()


async def start_step(run_id: uuid.UUID, name: str) -> uuid.UUID:
    """Return the id of the step's row.

    A step that was waiting, or whose worker died, continues in the row it already has.
    """
    async with SessionLocal() as session:
        step = await session.scalar(
            select(RunStepRow).where(
                RunStepRow.run_id == run_id,
                RunStepRow.name == name,
                RunStepRow.status.in_(UNFINISHED),
            )
        )
        if step is None:
            step = RunStepRow(id=uuid.uuid4(), run_id=run_id, name=name)
            session.add(step)
        step.status = "running"
        await session.commit()
        return step.id


async def finish_step(step_id: uuid.UUID, output: dict[str, Any]) -> None:
    async with SessionLocal() as session:
        await session.execute(
            update(RunStepRow)
            .where(RunStepRow.id == step_id)
            .values(status="succeeded", output=output, finished_at=func.now())
        )
        await session.commit()


def _last_finished_step(run_id: uuid.UUID) -> Select[tuple[str]]:
    return (
        select(RunStepRow.name)
        .where(RunStepRow.run_id == run_id, RunStepRow.status == "succeeded")
        .order_by(RunStepRow.started_at.desc())
        .limit(1)
    )


async def _enqueue(
    session: AsyncSession, run_id: uuid.UUID, decision: dict[str, Any] | None = None
) -> None:
    await session.flush()
    job = RunJob(id=uuid.uuid4(), run_id=run_id, decision=decision)
    queue.enqueue(session, JOB_KIND, job.to_payload(), id=job.id)
    await session.flush()
    await session.execute(update(RunRow).where(RunRow.id == run_id).values(job_id=job.id))


async def _move(
    session: AsyncSession,
    run_id: uuid.UUID,
    *,
    from_statuses: tuple[RunStatus, ...],
    to: RunStatus,
) -> bool:
    # One UPDATE both checks and changes the status, so of two requests only one gets through.
    moved = await session.scalar(
        update(RunRow)
        .where(RunRow.id == run_id, RunRow.status.in_(from_statuses))
        .values(status=to, error=None, finished_at=None)
        .returning(RunRow.id)
    )
    return moved is not None


async def _settle(
    session: AsyncSession, run_id: uuid.UUID, status: RunStatus, error: str | None = None
) -> None:
    finished_at = None if status in ACTIVE else datetime.now(UTC)
    await session.execute(
        update(RunRow)
        .where(RunRow.id == run_id)
        .values(status=status, error=error, finished_at=finished_at)
    )
    if status in ("waiting", "failed", "cancelled"):
        # The run stopped inside its last step, unless that one had just finished.
        last_step = (
            select(RunStepRow.id)
            .where(RunStepRow.run_id == run_id)
            .order_by(RunStepRow.started_at.desc())
            .limit(1)
            .scalar_subquery()
        )
        await session.execute(
            update(RunStepRow)
            .where(RunStepRow.id == last_step, RunStepRow.status != "succeeded")
            .values(status=status, error=error, finished_at=finished_at)
        )
