"""The job that moves a run forward, until it ends, needs a person, or has to pause."""

import uuid
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StateSnapshot
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db import SessionLocal
from app.engine.jobs.worker import JobHandler, Payload
from app.engine.llm.client import LLMClient
from app.engine.runs import store as runs
from app.engine.runs.step import RunContext, RunGraph, Step, perform
from app.engine.runs.store import RunJob
from app.tables import RunRow, RunStatus


class RunExecutor:
    """Runs both graphs: the one that makes a video, and the one that plans it.

    It is given them, and imports neither. So it knows how a run moves, and not what it makes.
    """

    def __init__(
        self,
        *,
        pipeline: RunGraph,
        plan_graph: RunGraph,
        steps: Mapping[str, Step],
        abandon: Callable[[uuid.UUID], Awaitable[None]],
        llm: LLMClient,
    ) -> None:
        """`steps` can be tried alone. `abandon` closes what a run that stopped had begun."""
        self._pipeline = pipeline
        self._plan_graph = plan_graph
        self._steps = steps
        self._abandon = abandon
        self._llm = llm

    @property
    def handler(self) -> JobHandler:
        return JobHandler(self.run, on_failed=self.on_failed, on_cancelled=self.on_cancelled)

    async def run(self, payload: Payload) -> None:
        job = RunJob.from_payload(payload)
        async with SessionLocal() as session:
            query = select(RunRow).where(RunRow.id == job.run_id)
            run = (await session.scalars(query.options(selectinload(RunRow.content)))).one()
        if run.only_step:
            await self._try_step(job, run)
        else:
            await self._follow_graph(job, run)

    async def _try_step(self, job: RunJob, run: RunRow) -> None:
        assert run.only_step and run.input is not None  # the table has both or neither
        await runs.mark(job, "running")
        await perform(self._steps, run.only_step, run.input, self._context(run))
        await runs.mark(job, "succeeded")

    async def _follow_graph(self, job: RunJob, run: RunRow) -> None:
        graph = self._pipeline if run.settings is None else self._plan_graph
        config: RunnableConfig = {"configurable": {"thread_id": str(run.id)}}
        snapshot = await graph.aget_state(config)

        if needs_work(snapshot, job.decision):
            await runs.mark(job, "running")
            given = next_input(job, run, snapshot)
            # One step at a time, so that a person can still say where to pause while it runs.
            while not await runs.has_to_pause(run.id):
                await graph.ainvoke(
                    given,
                    config,
                    context=self._context(run),
                    interrupt_after="*",
                    # Save each step before the next one, so a crash repeats one step at most.
                    durability="sync",
                )
                snapshot = await graph.aget_state(config)
                if snapshot.interrupts or not snapshot.next:
                    break
                given = None

        await runs.mark(job, status_at(snapshot))

    def _context(self, run: RunRow) -> RunContext:
        return RunContext(run_id=run.id, llm=self._llm)

    async def on_failed(self, payload: Payload, reason: str) -> None:
        job = RunJob.from_payload(payload)
        await self._abandon(job.run_id)
        await runs.mark(job, "failed", reason)

    async def on_cancelled(self, payload: Payload, reason: str) -> None:
        job = RunJob.from_payload(payload)
        await self._abandon(job.run_id)
        await runs.mark(job, "cancelled")


def needs_work(snapshot: StateSnapshot, decision: dict[str, Any] | None) -> bool:
    """Look at where the run really is, because this job may have been started before.

    Its first worker may have died after the graph moved on. Then the decision was already used,
    and must not be taken as the answer to the next question.
    """
    if snapshot.interrupts:
        waiting_step = snapshot.interrupts[0].value["step_id"]
        return decision is not None and decision["step_id"] == waiting_step
    finished = bool(snapshot.values) and not snapshot.next
    return not finished


def next_input(
    job: RunJob, run: RunRow, snapshot: StateSnapshot
) -> dict[str, Any] | Command | None:
    if snapshot.interrupts:
        return Command(resume=job.decision)
    if snapshot.next:
        return None  # continue with the step that was about to run
    return {"exercise": run.exercise} if run.settings is None else {"settings": run.settings}


def status_at(snapshot: StateSnapshot) -> RunStatus:
    if snapshot.interrupts:
        return "waiting"
    return "paused" if snapshot.next else "succeeded"
