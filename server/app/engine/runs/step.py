"""What a step is, and how one is run. Both graphs are built from this."""

import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from pydantic import BaseModel, ConfigDict, ValidationError

from app.engine.llm.client import LLMClient
from app.engine.runs import store as runs


class StepError(Exception):
    """The step can't be done. Its message is shown to the person."""


class StepInput(BaseModel):
    # A misspelled name must not go unnoticed when someone types the input.
    model_config = ConfigDict(extra="forbid")

    @classmethod
    def pick(cls, state: Mapping[str, Any]) -> dict[str, Any]:
        """The part of the state that this step looks at."""
        return {name: state[name] for name in cls.model_fields if name in state}

    @classmethod
    def arrange(cls, given: dict[str, Any]) -> dict[str, Any]:
        """The same values in the order of the model, to be read by a person.

        The database sorts names by their length. An input that isn't complete stays as it is.
        """
        try:
            return cls.model_validate(given).model_dump(mode="json", exclude_unset=True)
        except ValidationError:
            return given


@dataclass(frozen=True)
class RunContext:
    """What the steps need but must not be saved with the state."""

    run_id: uuid.UUID
    llm: LLMClient


# A graph whose steps get that context. The state is a different one in each graph.
RunGraph = CompiledStateGraph[Any, RunContext, Any, Any]


@dataclass(frozen=True)
class StepContext:
    run_id: uuid.UUID
    step_id: uuid.UUID
    llm: LLMClient


@dataclass(frozen=True)
class Step:
    run: Callable[[Any, StepContext], Awaitable[Mapping[str, Any]]]
    input: type[StepInput]


async def perform(
    steps: Mapping[str, Step], name: str, state: Mapping[str, Any], context: RunContext
) -> Mapping[str, Any]:
    """Run one step, and record when it ran and what it gave."""
    step = steps[name]
    step_id = await runs.start_step(context.run_id, name)
    # A failure isn't recorded here: the job that does the work marks the run and its step.
    given = step.input.model_validate(step.input.pick(state))
    changes = await step.run(given, StepContext(context.run_id, step_id, context.llm))
    await runs.finish_step(step_id, dict(changes))
    return changes


def node_of(steps: Mapping[str, Step], name: str) -> Callable[..., Awaitable[Mapping[str, Any]]]:
    """A step as LangGraph wants it: from the state to what changes in it."""

    async def node(state: dict[str, Any], runtime: Runtime[RunContext]) -> Mapping[str, Any]:
        return await perform(steps, name, state, runtime.context)

    return node
