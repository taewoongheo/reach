"""The steps of the pipeline. Each takes its input and returns what it changes in the state."""

import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from langgraph.types import interrupt
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.llm.client import LLMClient
from app.pipeline import runs
from app.pipeline.inputs import (
    ApprovePlanInput,
    AssembleVideoInput,
    CheckRulesInput,
    MakeAssetsInput,
    MakeVoiceInput,
    RenderVideoInput,
    StepInput,
    SuggestStuckPointsInput,
    WritePlanInput,
    WriteShotsInput,
)
from app.pipeline.state import PipelineContext, PipelineState, StepName
from app.planning import planner
from app.planning.rules import check_plan
from app.planning.template import build_plan
from app.production import narration, scenes, shots
from app.tables import AssetRow
from app.video import renders, store
from app.video.assemble import assemble


class StepError(Exception):
    pass


@dataclass(frozen=True)
class StepContext:
    run_id: uuid.UUID
    step_id: uuid.UUID
    llm: LLMClient


async def suggest_stuck_points(
    given: SuggestStuckPointsInput, context: StepContext
) -> PipelineState:
    found = await planner.suggest_stuck_points(context.llm, given.exercise, step_id=context.step_id)
    return {
        "stuck_points": [option.model_dump() for option in found.options],
        "chosen": found.recommended,
    }


async def write_plan(given: WritePlanInput, context: StepContext) -> PipelineState:
    draft = await planner.write_draft(
        context.llm,
        given.exercise,
        given.stuck_points[given.chosen],
        previous=given.draft,
        violations=given.violations,
        feedback=given.feedback,
        step_id=context.step_id,
    )
    return {
        "draft": draft.model_dump(),
        "plan": build_plan(given.exercise, draft).model_dump(),
        "writes": given.writes + 1,
    }


async def check_rules(given: CheckRulesInput, context: StepContext) -> PipelineState:
    violations = check_plan(given.plan)
    return {"violations": [violation.model_dump() for violation in violations]}


async def approve_plan(given: ApprovePlanInput, context: StepContext) -> PipelineState:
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
    if decision["chosen"] != given.chosen:
        # Another stuck point is another episode, so the old draft is no longer a starting point.
        changes |= {"draft": None, "violations": []}
    return changes


async def make_voice(given: MakeVoiceInput, context: StepContext) -> PipelineState:
    """Comes before the pictures, because the voice decides how long each scene lasts."""
    recording = await narration.record(context.run_id, given.plan)
    return {"narration": recording.model_dump(mode="json")}


async def write_shots(given: WriteShotsInput, context: StepContext) -> PipelineState:
    """A step of its own, so trying `make_assets` again asks for exactly the same pictures."""
    written = await shots.write_shots(
        context.llm, given.plan, given.narration, step_id=context.step_id
    )
    return {"shots": {slot: shot.model_dump() for slot, shot in written.items()}}


async def make_assets(given: MakeAssetsInput, context: StepContext) -> PipelineState:
    """Make every scene. Without a key for the service, the scenes stay placeholders."""
    files: dict[str, uuid.UUID | None] = await scenes.closing_scenes()
    if settings.muse_api_key.get_secret_value():
        seconds = {slot: given.narration.seconds_of(slot) for slot in given.shots}
        files |= await scenes.make_scenes(context.run_id, given.shots, seconds)
    return {"assets": {slot: str(id) if id else None for slot, id in files.items()}}


async def assemble_video(given: AssembleVideoInput, context: StepContext) -> PipelineState:
    pictures = {slot: id for slot, id in given.assets.items() if id}
    needed = {*pictures.values(), given.narration.asset_id} - {None}
    async with SessionLocal() as session:
        rows = await session.scalars(select(AssetRow).where(AssetRow.id.in_(needed)))
        files = {asset.id: asset for asset in rows}
        if missing := needed - files.keys():
            raise StepError(f"없는 파일입니다: {', '.join(map(str, missing))}")
        document = assemble(given.plan, given.narration, given.shots, pictures, files)
        video_id = await store.create(session, context.run_id, document)
        await session.commit()
    return {"video_id": str(video_id)}


async def render_video(given: RenderVideoInput, context: StepContext) -> PipelineState:
    async with SessionLocal() as session:
        video = await store.load(session, given.video_id)
        # A worker that died in this step left a render behind. That one is finished first.
        render = await renders.find_unfinished(session, video) or renders.request(session, video)
        await session.commit()
    await renders.perform(render.id)
    return {"render_id": str(render.id)}


@dataclass(frozen=True)
class Step:
    run: Callable[[Any, StepContext], Awaitable[PipelineState]]
    input: type[StepInput]


STEPS: dict[StepName, Step] = {
    "suggest_stuck_points": Step(suggest_stuck_points, SuggestStuckPointsInput),
    "write_plan": Step(write_plan, WritePlanInput),
    "check_rules": Step(check_rules, CheckRulesInput),
    "approve_plan": Step(approve_plan, ApprovePlanInput),
    "make_voice": Step(make_voice, MakeVoiceInput),
    "write_shots": Step(write_shots, WriteShotsInput),
    "make_assets": Step(make_assets, MakeAssetsInput),
    "assemble_video": Step(assemble_video, AssembleVideoInput),
    "render_video": Step(render_video, RenderVideoInput),
}


async def perform(
    name: StepName, state: Mapping[str, Any], context: PipelineContext
) -> PipelineState:
    """Run one step, and record when it ran and what it gave."""
    step = STEPS[name]
    step_id = await runs.start_step(context.run_id, name)
    # A failure isn't recorded here: the job that does the work marks the run and its step.
    given = step.input.model_validate(step.input.pick(state))
    changes = await step.run(given, StepContext(context.run_id, step_id, context.llm))
    await runs.finish_step(step_id, changes)
    return changes
