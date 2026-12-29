"""The job that moves a run forward, until it ends, needs a person, or has to pause."""

import uuid
from typing import Any

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db import SessionLocal
from app.jobs.worker import JobHandler, Payload
from app.llm.client import LLMClient
from app.pipeline import runs
from app.pipeline.runs import RunJob
from app.pipeline.state import PipelineContext, PipelineState
from app.pipeline.steps import perform
from app.production import scenes
from app.tables import RunRow, RunStatus
from app.video import renders


class PipelineExecutor:
    def __init__(self, graph: CompiledStateGraph, llm: LLMClient) -> None:
        self._graph = graph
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
        await runs.mark(job, "running")
        await perform(run.only_step, run.input, self._context(run))
        await runs.mark(job, "succeeded")

    async def _follow_graph(self, job: RunJob, run: RunRow) -> None:
        config = {"configurable": {"thread_id": str(run.id)}}
        snapshot = await self._graph.aget_state(config)

        if needs_work(snapshot, job.decision):
            await runs.mark(job, "running")
            given = next_input(job, run, snapshot)
            # One step at a time, so that a person can still say where to pause while it runs.
            while not await runs.has_to_pause(run.id):
                await self._graph.ainvoke(
                    given,
                    config,
                    context=self._context(run),
                    interrupt_after="*",
                    # Save each step before the next one, so a crash repeats one step at most.
                    durability="sync",
                )
                snapshot = await self._graph.aget_state(config)
                if snapshot.interrupts or not snapshot.next:
                    break
                given = None

        await runs.mark(job, status_at(snapshot))

    def _context(self, run: RunRow) -> PipelineContext:
        return PipelineContext(run_id=run.id, llm=self._llm)

    async def on_failed(self, payload: Payload, reason: str) -> None:
        job = RunJob.from_payload(payload)
        await close_unfinished_work(job.run_id)
        await runs.mark(job, "failed", reason)

    async def on_cancelled(self, payload: Payload, reason: str) -> None:
        job = RunJob.from_payload(payload)
        await close_unfinished_work(job.run_id)
        await runs.mark(job, "cancelled")


async def close_unfinished_work(run_id: uuid.UUID) -> None:
    await scenes.abandon(run_id)
    await renders.abandon(run_id)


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


def next_input(job: RunJob, run: RunRow, snapshot: StateSnapshot) -> PipelineState | Command | None:
    if snapshot.interrupts:
        return Command(resume=job.decision)
    if snapshot.next:
        return None  # continue with the step that was about to run
    return {"exercise": run.exercise}


def status_at(snapshot: StateSnapshot) -> RunStatus:
    if snapshot.interrupts:
        return "waiting"
    return "paused" if snapshot.next else "succeeded"
