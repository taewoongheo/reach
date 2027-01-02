"""The steps of a plan run. Each takes its input and returns what it changes in the state."""

import uuid
from typing import Any

from langgraph.types import interrupt
from sqlalchemy import select

from app.db import SessionLocal
from app.engine.runs.step import Step, StepContext, StepError, StepInput
from app.planning.draft.settings import PlanSettings
from app.planning.draft.state import (
    Candidate,
    Evidence,
    JudgedTopic,
    Line,
    Material,
    PlanState,
    Problem,
)
from app.planning.draft.work import evidence, materials, script, topics
from app.planning.formats import store as formats
from app.planning.formats.schema import Format
from app.tables import ContentRow, PlanRow

# After this many draws without a usable topic, something is wrong with the data or the settings.
MAX_DRAWS = 3


class PickFormatInput(StepInput):
    pass


async def pick_format(given: PickFormatInput, context: StepContext) -> PlanState:
    """There is only one format so far. With more of them, the better one has to be chosen here."""
    async with SessionLocal() as session:
        known = await formats.load_all(session)
    if not known:
        raise StepError(
            "포맷이 없습니다. python -m app.planning.references formats를 먼저 실행하세요"
        )
    format_id, format = next(iter(known.items()))
    return {"format_id": str(format_id), "format": format.model_dump(mode="json")}


class DrawMaterialsInput(StepInput):
    settings: PlanSettings
    draws: int = 0
    # Not known before the first draw of a run.
    is_exploration: bool | None = None


async def draw_materials(given: DrawMaterialsInput, context: StepContext) -> PlanState:
    if given.draws == MAX_DRAWS:
        raise StepError(
            f"재료를 {MAX_DRAWS}번 뽑았지만 대본까지 쓸 수 있는 주제가 없었습니다. "
            "변수를 바꿔 새로 기획해 보세요"
        )
    settings, explores = given.settings, given.is_exploration
    async with SessionLocal() as session:
        if explores is None:
            explores = await materials.has_to_explore(
                session, context.run_id, settings.explore_every
            )
        draw = materials.draw_promising if explores else materials.draw_proven
        drawn = await draw(session, settings)
    return {
        "is_exploration": explores,
        "materials": [material.model_dump() for material in drawn],
        "draws": given.draws + 1,
    }


class ProposeTopicsInput(StepInput):
    settings: PlanSettings
    format: Format
    is_exploration: bool
    materials: list[Material]
    tried: list[str] = []
    ruled_out: list[str] = []


async def propose_topics(given: ProposeTopicsInput, context: StepContext) -> PlanState:
    async with SessionLocal() as session:
        others = await topics.had_their_turn(session, given.settings.skip_recent)
    candidates = await topics.propose(
        context.llm,
        given.format,
        given.materials,
        avoid=[*others, *given.tried, *given.ruled_out],
        invent=given.settings.exploration.invented if given.is_exploration else 0,
        step_id=context.step_id,
    )
    return {"candidates": [candidate.model_dump() for candidate in candidates]}


class FindStudiesInput(StepInput):
    settings: PlanSettings
    format: Format
    candidates: list[Candidate]


async def find_studies(given: FindStudiesInput, context: StepContext) -> PlanState:
    """Look for every topic, because one that nobody has tested can't be made."""
    async with SessionLocal() as session:
        sources = {
            candidate.topic: await evidence.find_studies(
                session, given.format, candidate.topic, given.settings
            )
            for candidate in given.candidates
        }
    return {"sources": {topic: list(map(str, found)) for topic, found in sources.items()}}


class JudgeTopicsInput(StepInput):
    format: Format
    candidates: list[Candidate]
    sources: dict[str, list[uuid.UUID]]
    ruled_out: list[str] = []


async def judge_topics(given: JudgeTopicsInput, context: StepContext) -> PlanState:
    async with SessionLocal() as session:
        studies = {
            topic: await evidence.read_sources(session, source_ids)
            for topic, source_ids in given.sources.items()
        }
    judged = await topics.judge(
        context.llm, given.format, given.candidates, studies, step_id=context.step_id
    )
    waiting = topics.rank(judged)
    usable = {topic.topic for topic in waiting}
    return {
        "judged": [topic.model_dump(mode="json") for topic in judged],
        "waiting": [topic.model_dump(mode="json") for topic in waiting],
        "ruled_out": [
            *given.ruled_out,
            *(topic.topic for topic in judged if topic.topic not in usable),
        ],
    }


class PickTopicInput(StepInput):
    waiting: list[JudgedTopic]
    tried: list[str] = []


async def pick_topic(given: PickTopicInput, context: StepContext) -> PlanState:
    """Take the best topic that is left, and forget everything about the one before it."""
    topic, *waiting = given.waiting
    return {
        "topic": topic.model_dump(mode="json"),
        "waiting": [other.model_dump(mode="json") for other in waiting],
        "tried": [*given.tried, topic.topic],
        "queries": {},
        "evidence": [],
        "script": None,
        "labels": {},
        "missing": None,
        "problem": None,
        "feedback": None,
        "writes": 0,
    }


class WriteQueriesInput(StepInput):
    format: Format
    topic: JudgedTopic


async def write_queries(given: WriteQueriesInput, context: StepContext) -> PlanState:
    queries = await evidence.write_queries(
        context.llm, given.format, given.topic.topic, step_id=context.step_id
    )
    return {"queries": queries}


class FindEvidenceInput(StepInput):
    settings: PlanSettings
    format_id: uuid.UUID
    format: Format
    topic: JudgedTopic
    queries: dict[str, str]


async def find_evidence(given: FindEvidenceInput, context: StepContext) -> PlanState:
    async with SessionLocal() as session:
        found = await evidence.find(
            session,
            given.format,
            given.format_id,
            given.queries,
            given.settings,
            study=given.topic.study,
        )
    return {"evidence": [item.model_dump(mode="json") for item in found]}


class WriteScriptInput(StepInput):
    format: Format
    topic: JudgedTopic
    evidence: list[Evidence]
    # The rest is there only when a script is written again.
    script: list[Line] | None = None
    problem: Problem | None = None
    feedback: str | None = None
    writes: int = 0


async def write_script(given: WriteScriptInput, context: StepContext) -> PlanState:
    draft = await script.write(
        context.llm,
        given.format,
        given.topic.topic,
        given.evidence,
        previous=given.script,
        problem=given.problem.message if given.problem else None,
        feedback=given.feedback,
        step_id=context.step_id,
    )
    return {
        "script": [line.model_dump() for line in draft.lines],
        "labels": draft.labels.model_dump(),
        "missing": draft.missing,
        "writes": given.writes + 1,
    }


class CheckScriptInput(StepInput):
    format: Format
    evidence: list[Evidence]
    script: list[Line]
    missing: str | None = None


async def check_script(given: CheckScriptInput, context: StepContext) -> PlanState:
    problem = script.check(given.format, given.script, given.evidence, given.missing)
    return {"problem": problem.model_dump() if problem else None}


class ApproveScriptInput(StepInput):
    pass


async def approve_script(given: ApproveScriptInput, context: StepContext) -> PlanState:
    # The first time, this line stops the graph. After a person decides, the step runs again from
    # its beginning, and this line returns the decision.
    decision: dict[str, Any] = interrupt({"step_id": str(context.step_id)})
    return {
        "action": decision["action"],
        "feedback": decision["reason"],
        # A person who sends topics back is no sign that the loop can't find any.
        "writes": 0,
        "draws": 0,
    }


class SavePlanInput(StepInput):
    format_id: uuid.UUID
    topic: JudgedTopic
    script: list[Line]
    labels: dict[str, str]
    is_exploration: bool


async def save_plan(given: SavePlanInput, context: StepContext) -> PlanState:
    """Turn the approved script into a content, which then shows up with all the others."""
    async with SessionLocal() as session:
        # The worker may have died right after saving.
        saved = select(PlanRow.content_id).where(PlanRow.run_id == context.run_id)
        content_id = await session.scalar(saved)
        if content_id is None:
            content_id = uuid.uuid4()
            session.add(ContentRow(id=content_id))
            await session.flush()
            session.add(
                PlanRow(
                    run_id=context.run_id,
                    content_id=content_id,
                    format_id=given.format_id,
                    topic=given.topic.topic,
                    script=[line.model_dump() for line in given.script],
                    reasons=[answer.model_dump() for answer in given.topic.answers],
                    labels=given.labels,
                    is_exploration=given.is_exploration,
                )
            )
            await session.commit()
    return {"content_id": str(content_id)}


# The names are those of `PlanStepName`.
STEPS: dict[str, Step] = {
    "pick_format": Step(pick_format, PickFormatInput),
    "draw_materials": Step(draw_materials, DrawMaterialsInput),
    "propose_topics": Step(propose_topics, ProposeTopicsInput),
    "find_studies": Step(find_studies, FindStudiesInput),
    "judge_topics": Step(judge_topics, JudgeTopicsInput),
    "pick_topic": Step(pick_topic, PickTopicInput),
    "write_queries": Step(write_queries, WriteQueriesInput),
    "find_evidence": Step(find_evidence, FindEvidenceInput),
    "write_script": Step(write_script, WriteScriptInput),
    "check_script": Step(check_script, CheckScriptInput),
    "approve_script": Step(approve_script, ApproveScriptInput),
    "save_plan": Step(save_plan, SavePlanInput),
}
