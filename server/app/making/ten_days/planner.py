"""The two questions the planner asks the language model."""

import uuid
from pathlib import Path

from app.config import settings
from app.engine.llm.client import LLMClient
from app.engine.llm.prompts import load_prompt
from app.making.ten_days.schema import PlanDraft, StuckPoint, StuckPointOptions, Violation

PROMPTS = Path(__file__).parent / "prompts"


async def suggest_stuck_points(
    llm: LLMClient, exercise: str, *, step_id: uuid.UUID | None = None
) -> StuckPointOptions:
    return await llm.ask(
        StuckPointOptions,
        purpose="suggest_stuck_points",
        model=settings.planner_model,
        system=load_prompt(PROMPTS / "system.md"),
        prompt=load_prompt(PROMPTS / "suggest_stuck_points.md", exercise=exercise),
        step_id=step_id,
    )


async def write_draft(
    llm: LLMClient,
    exercise: str,
    stuck_point: StuckPoint,
    *,
    previous: PlanDraft | None = None,
    violations: list[Violation] | None = None,
    feedback: str | None = None,
    step_id: uuid.UUID | None = None,
) -> PlanDraft:
    """Write a plan, or fix `previous` when there is something to fix.

    Feedback can also come without a previous draft, when the person chose another stuck point.
    """
    prompt = load_prompt(
        PROMPTS / "write_plan.md",
        exercise=exercise,
        title=stuck_point.title,
        beginner_words=stuck_point.beginner_words,
        cue=stuck_point.cue,
    )
    if feedback:
        prompt += load_prompt(PROMPTS / "feedback.md", feedback=feedback)
    if previous and (violations or feedback):
        problems = [f"- {v.slot or '전체'}: {v.message}" for v in violations or []]
        prompt += load_prompt(
            PROMPTS / "revise_plan.md",
            draft=previous.model_dump_json(indent=2),
            problems="\n".join(problems) or "규칙에 어긋난 곳은 없다.",
        )
    return await llm.ask(
        PlanDraft,
        purpose="write_plan",
        model=settings.planner_model,
        system=load_prompt(PROMPTS / "system.md"),
        prompt=prompt,
        step_id=step_id,
    )
