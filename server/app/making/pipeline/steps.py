"""The steps of the pipeline. Each takes its input and returns what it changes in the state."""

import uuid

from langgraph.types import interrupt
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.engine.runs.step import Step, StepContext, StepError
from app.making.pipeline.inputs import (
    ApprovePlanInput,
    AssembleVideoInput,
    CheckRulesInput,
    MakeAssetsInput,
    MakeVoiceInput,
    RenderVideoInput,
    SuggestStuckPointsInput,
    WritePlanInput,
    WriteShotsInput,
)
from app.making.pipeline.state import PipelineState
from app.making.production.pictures import scenes, shots
from app.making.production.voice import narration
from app.making.ten_days import planner
from app.making.ten_days.rules import check_plan
from app.making.ten_days.schema import Slot
from app.making.ten_days.template import build_plan
from app.making.video import store
from app.making.video.assemble import assemble
from app.making.video.rendering import renders
from app.tables import AssetRow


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
    files: dict[Slot, uuid.UUID | None] = await scenes.closing_scenes()
    if settings.muse_api_key.get_secret_value():
        seconds: dict[Slot, float] = {
            slot: given.narration.seconds_of(slot) for slot in given.shots
        }
        files |= await scenes.make_scenes(context.run_id, given.shots, seconds)
    return {"assets": {slot: str(id) if id else None for slot, id in files.items()}}


async def assemble_video(given: AssembleVideoInput, context: StepContext) -> PipelineState:
    pictures: dict[Slot, uuid.UUID] = {slot: id for slot, id in given.assets.items() if id}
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


# The names are those of `StepName`.
STEPS: dict[str, Step] = {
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


async def abandon(run_id: uuid.UUID) -> None:
    """Close what the steps had begun when their run stopped."""
    await scenes.abandon(run_id)
    await renders.abandon(run_id)
