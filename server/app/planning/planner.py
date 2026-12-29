"""The two questions the planner asks the language model."""

import uuid
from pathlib import Path
from string import Template

from app.config import settings
from app.llm.client import LLMClient
from app.planning.schema import PlanDraft, StuckPoint, StuckPointOptions, Violation

PROMPTS = Path(__file__).parent / "prompts"


async def suggest_stuck_points(
    llm: LLMClient, exercise: str, *, step_id: uuid.UUID | None = None
) -> StuckPointOptions:
    return await llm.ask(
        StuckPointOptions,
        purpose="suggest_stuck_points",
        model=settings.planner_model,
        system=load_prompt("system"),
        prompt=load_prompt("suggest_stuck_points", exercise=exercise),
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
    """Write a plan, or fix `previous` when there is something to fix."""
    prompt = load_prompt(
        "write_plan",
        exercise=exercise,
        title=stuck_point.title,
        beginner_words=stuck_point.beginner_words,
        cue=stuck_point.cue,
    )
    problems = [f"- {v.slot or '전체'}: {v.message}" for v in violations or []]
    if feedback:
        problems.append(f"- 검토한 사람의 말: {feedback}")
    if previous and problems:
        prompt += load_prompt(
            "revise_plan",
            draft=previous.model_dump_json(indent=2),
            problems="\n".join(problems),
        )
    return await llm.ask(
        PlanDraft,
        purpose="write_plan",
        model=settings.planner_model,
        system=load_prompt("system"),
        prompt=prompt,
        step_id=step_id,
    )


def load_prompt(name: str, **values: str) -> str:
    # Read on every call, so an edited prompt takes effect without a restart.
    return Template((PROMPTS / f"{name}.md").read_text()).substitute(values)
