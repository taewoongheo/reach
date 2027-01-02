"""The process that does the long work: `python -m app.worker`."""

import asyncio
import logging
import signal

from app.engine.jobs.worker import Worker
from app.engine.llm.client import llm
from app.engine.runs import store as runs
from app.engine.runs.checkpoints import open_checkpointer
from app.engine.runs.executor import RunExecutor
from app.making.pipeline.graph import build_graph
from app.making.pipeline.steps import STEPS, abandon
from app.making.video.rendering import renders
from app.planning.draft.graph import build_plan_graph


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    async with open_checkpointer() as checkpointer:
        executor = RunExecutor(
            pipeline=build_graph(checkpointer),
            plan_graph=build_plan_graph(checkpointer),
            steps=STEPS,
            abandon=abandon,
            llm=llm,
        )
        worker = Worker({runs.JOB_KIND: executor.handler, renders.JOB_KIND: renders.handler})
        await run_until_stopped(worker)


async def run_until_stopped(worker: Worker) -> None:
    task = asyncio.create_task(worker.run_forever())
    # Cancelling lets each running job be handed back before the process ends.
    loop = asyncio.get_running_loop()
    for number in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(number, task.cancel)
    try:
        await task
    except asyncio.CancelledError:
        logging.info("worker stopped")


if __name__ == "__main__":
    asyncio.run(main())
