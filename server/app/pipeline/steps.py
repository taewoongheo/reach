"""The steps of the pipeline. Each takes the state and returns the values it changes."""

import uuid
from collections.abc import Awaitable, Callable

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from app.llm.client import LLMClient
from app.pipeline import runs
from app.pipeline.state import PipelineContext, PipelineState
from app.planning import planner
from app.planning.rules import check_plan
from app.planning.schema import Plan, PlanDraft, StuckPoint, Violation
from app.planning.template import build_plan

Step = Callable[[PipelineState, LLMClient, uuid.UUID], Awaitable[PipelineState]]


def recorded(name: str, step: Step):
    """Make a LangGraph node of `step` that also records when it ran and what it gave."""

    async def node(state: PipelineState, runtime: Runtime[PipelineContext]) -> PipelineState:
        step_id = await runs.start_step(runtime.context.run_id, name)
        # A failure isn't recorded here: the job that runs the graph marks the run and its step.
        changes = await step(state, runtime.context.llm, step_id)
        await runs.finish_step(step_id, changes)
        return changes

    return node


async def suggest_stuck_points(
    state: PipelineState, llm: LLMClient, step_id: uuid.UUID
) -> PipelineState:
    found = await planner.suggest_stuck_points(llm, state["exercise"], step_id=step_id)
    return {
        "stuck_points": [option.model_dump() for option in found.options],
        "chosen": found.recommended,
    }


async def write_plan(state: PipelineState, llm: LLMClient, step_id: uuid.UUID) -> PipelineState:
    previous = state.get("draft")
    draft = await planner.write_draft(
        llm,
        state["exercise"],
        StuckPoint.model_validate(state["stuck_points"][state["chosen"]]),
        previous=PlanDraft.model_validate(previous) if previous else None,
        violations=[Violation.model_validate(v) for v in state.get("violations", [])],
        feedback=state.get("feedback"),
        step_id=step_id,
    )
    return {
        "draft": draft.model_dump(),
        "plan": build_plan(state["exercise"], draft).model_dump(),
        "writes": state.get("writes", 0) + 1,
    }


async def check_rules(state: PipelineState, llm: LLMClient, step_id: uuid.UUID) -> PipelineState:
    violations = check_plan(Plan.model_validate(state["plan"]))
    return {"violations": [violation.model_dump() for violation in violations]}


async def approve_plan(state: PipelineState, llm: LLMClient, step_id: uuid.UUID) -> PipelineState:
    # The first time, this line stops the graph. After a person decides, the step runs again from
    # its beginning, and this line returns the decision.
    decision = interrupt({"step_id": str(step_id)})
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
