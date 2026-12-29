"""The steps of the pipeline. Each takes the state and returns the values it changes."""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from langgraph.runtime import Runtime
from langgraph.types import interrupt
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.llm.client import LLMClient
from app.pipeline import runs
from app.pipeline.state import PipelineContext, PipelineState
from app.planning import planner
from app.planning.rules import check_plan
from app.planning.schema import Plan, PlanDraft, StuckPoint, Violation
from app.planning.template import build_plan
from app.production import narration, scenes, shots
from app.production.narration import Narration
from app.production.shots import Shot
from app.tables import AssetRow
from app.video import renders, store
from app.video.assemble import assemble


@dataclass(frozen=True)
class StepContext:
    run_id: uuid.UUID
    step_id: uuid.UUID
    llm: LLMClient


Step = Callable[[PipelineState, StepContext], Awaitable[PipelineState]]


def recorded(name: str, step: Step):
    """Make a LangGraph node of `step` that also records when it ran and what it gave."""

    async def node(state: PipelineState, runtime: Runtime[PipelineContext]) -> PipelineState:
        run_id = runtime.context.run_id
        step_id = await runs.start_step(run_id, name)
        # A failure isn't recorded here: the job that runs the graph marks the run and its step.
        changes = await step(state, StepContext(run_id, step_id, runtime.context.llm))
        await runs.finish_step(step_id, changes)
        return changes

    return node


async def suggest_stuck_points(state: PipelineState, context: StepContext) -> PipelineState:
    found = await planner.suggest_stuck_points(
        context.llm, state["exercise"], step_id=context.step_id
    )
    return {
        "stuck_points": [option.model_dump() for option in found.options],
        "chosen": found.recommended,
    }


async def write_plan(state: PipelineState, context: StepContext) -> PipelineState:
    previous = state.get("draft")
    draft = await planner.write_draft(
        context.llm,
        state["exercise"],
        StuckPoint.model_validate(state["stuck_points"][state["chosen"]]),
        previous=PlanDraft.model_validate(previous) if previous else None,
        violations=[Violation.model_validate(v) for v in state.get("violations", [])],
        feedback=state.get("feedback"),
        step_id=context.step_id,
    )
    return {
        "draft": draft.model_dump(),
        "plan": build_plan(state["exercise"], draft).model_dump(),
        "writes": state.get("writes", 0) + 1,
    }


async def check_rules(state: PipelineState, context: StepContext) -> PipelineState:
    violations = check_plan(Plan.model_validate(state["plan"]))
    return {"violations": [violation.model_dump() for violation in violations]}


async def approve_plan(state: PipelineState, context: StepContext) -> PipelineState:
    # The first time, this line stops the graph. After a person decides, the step runs again from
    # its beginning, and this line returns the decision.
    decision = interrupt({"step_id": str(context.step_id)})
    if decision["approved"]:
        return {"approved": True}

    changes: PipelineState = {
        "approved": False,
        "feedback": decision["feedback"],
        "chosen": decision["chosen"],
        "writes": 0,
    }
    if decision["chosen"] != state["chosen"]:
        # Another stuck point is another episode, so the old draft is no longer a starting point.
        changes |= {"draft": {}, "violations": []}
    return changes


async def make_voice(state: PipelineState, context: StepContext) -> PipelineState:
    """Comes before the pictures, because the voice decides how long each scene lasts."""
    recording = await narration.record(context.run_id, Plan.model_validate(state["plan"]))
    return {"narration": recording.model_dump(mode="json")}


async def write_shots(state: PipelineState, context: StepContext) -> PipelineState:
    """A step of its own, so trying `make_assets` again asks for exactly the same pictures."""
    written = await shots.write_shots(
        context.llm,
        Plan.model_validate(state["plan"]),
        Narration.model_validate(state["narration"]),
        step_id=context.step_id,
    )
    return {"shots": {slot: shot.model_dump() for slot, shot in written.items()}}


async def make_assets(state: PipelineState, context: StepContext) -> PipelineState:
    """Make every scene. Without a key for the service, the scenes stay placeholders."""
    files: dict[str, uuid.UUID | None] = await scenes.closing_scenes()
    if settings.muse_api_key.get_secret_value():
        voice = Narration.model_validate(state["narration"])
        orders = {slot: Shot.model_validate(shot) for slot, shot in state["shots"].items()}
        seconds = {slot: voice.seconds_of(slot) for slot in orders}
        files |= await scenes.make_scenes(context.run_id, orders, seconds)
    return {"assets": {slot: str(id) if id else None for slot, id in files.items()}}


async def assemble_video(state: PipelineState, context: StepContext) -> PipelineState:
    voice = Narration.model_validate(state["narration"])
    pictures = {slot: uuid.UUID(id) for slot, id in state["assets"].items() if id}
    async with SessionLocal() as session:
        ids = [*pictures.values(), voice.asset_id]
        rows = await session.scalars(select(AssetRow).where(AssetRow.id.in_(ids)))
        document = assemble(
            Plan.model_validate(state["plan"]),
            voice,
            {slot: Shot.model_validate(shot) for slot, shot in state["shots"].items()},
            pictures,
            {asset.id: asset for asset in rows},
        )
        video_id = await store.create(session, context.run_id, document)
        await session.commit()
    return {"video_id": str(video_id)}


async def render_video(state: PipelineState, context: StepContext) -> PipelineState:
    async with SessionLocal() as session:
        video = await store.load(session, uuid.UUID(state["video_id"]))
        # A worker that died in this step left a render behind. That one is finished first.
        render = await renders.find_unfinished(session, video) or renders.request(session, video)
        await session.commit()
    await renders.perform(render.id)
    return {"render_id": str(render.id)}
