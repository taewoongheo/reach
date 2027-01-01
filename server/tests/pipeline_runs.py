"""Starting runs through the API and doing their work, with a model that only pretends."""

from app.jobs.worker import Worker
from app.pipeline import runs
from app.pipeline.checkpoints import open_checkpointer
from app.pipeline.executor import RunExecutor
from app.pipeline.graph import build_graph
from app.plan_loop.graph import build_plan_loop
from tests.fakes import client
from tests.planning_samples import DEADLIFT, STUCK_POINTS
from tests.production_samples import EPISODE

OPTIONS = STUCK_POINTS.model_dump()
GOOD = DEADLIFT.model_dump()
SHOTS = EPISODE.model_dump()
BAD = DEADLIFT.model_copy(update={"muscles": ["glutes"]}).model_dump()


async def start(api) -> str:
    response = await api.post("/runs", json={"exercise": "Deadlift"})
    assert response.status_code == 201
    return response.json()["id"]


async def read(api, run_id: str) -> dict:
    return (await api.get(f"/runs/{run_id}")).json()


async def decide(api, run_id: str, **decision):
    """Decide about the plan that waits now, or about the one whose `step_id` is given."""
    waiting_step = (await read(api, run_id))["steps"][-1]["id"]
    return await api.post(f"/runs/{run_id}/decision", json={"step_id": waiting_step, **decision})


async def go(api, run_id: str, step: str | None):
    """Let the run go as far as the end of a step."""
    return await api.post(f"/runs/{run_id}/go", json={"step": step})


async def work(model) -> None:
    """Do every waiting job with a new worker, as after a restart."""
    async with open_checkpointer() as checkpointer:
        worker = new_worker(checkpointer, model)
        while await worker.run_next():
            pass


def new_worker(checkpointer, model, **options) -> Worker:
    executor = RunExecutor(
        pipeline=build_graph(checkpointer),
        plan_loop=build_plan_loop(checkpointer),
        llm=client(model),
    )
    return Worker({runs.JOB_KIND: executor.handler}, **options)


def step_names(run: dict) -> list[str]:
    return [step["name"] for step in run["steps"]]
