"""The job that moves a run forward, until it ends or needs a person."""

import uuid
from typing import Any

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot

from app.db import SessionLocal
from app.jobs.worker import JobHandler, Payload
from app.llm.client import LLMClient
from app.pipeline import runs
from app.pipeline.runs import RunJob
from app.pipeline.state import PipelineContext, PipelineState
from app.production import scenes
from app.tables import ContentRow, RunRow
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
        config = {"configurable": {"thread_id": str(job.run_id)}}
        snapshot = await self._graph.aget_state(config)

        if needs_work(snapshot, job.decision):
            await runs.mark(job, "running")
            await self._graph.ainvoke(
                await self._next_input(job, snapshot),
                config,
                context=PipelineContext(run_id=job.run_id, llm=self._llm),
                # Save each step before starting the next, so a crash repeats one step at most.
                durability="sync",
            )
            snapshot = await self._graph.aget_state(config)

        await runs.mark(job, "waiting" if snapshot.interrupts else "succeeded")

    async def _next_input(
        self, job: RunJob, snapshot: StateSnapshot
    ) -> PipelineState | Command | None:
        if snapshot.interrupts:
            return Command(resume=job.decision)
        if snapshot.next:
            return None  # continue with the step that was about to run
        async with SessionLocal() as session:
            run = await session.get_one(RunRow, job.run_id)
            content = await session.get_one(ContentRow, run.content_id)
            return {"exercise": content.exercise}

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
