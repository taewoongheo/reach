import uuid
from dataclasses import dataclass
from typing import Any, Literal, TypedDict

from app.llm.client import LLMClient

StepName = Literal[
    "suggest_stuck_points",
    "write_plan",
    "check_rules",
    "approve_plan",
    "make_voice",
    "write_shots",
    "make_assets",
    "assemble_video",
    "render_video",
]


class PipelineState(TypedDict, total=False):
    """What the steps hand to each other. LangGraph saves it after every step.

    Only plain JSON values: a saved class could no longer be read after the class changes.
    """

    exercise: str
    stuck_points: list[dict[str, Any]]
    chosen: int
    draft: dict[str, Any] | None
    plan: dict[str, Any]
    violations: list[dict[str, Any]]
    # How many times the plan was written since a person last looked at it.
    writes: int
    feedback: str | None
    approved: bool
    narration: dict[str, Any]
    # What to ask the picture model for, by scene.
    shots: dict[str, dict[str, Any]]
    # The file of each scene, or None while there is only a placeholder.
    assets: dict[str, str | None]
    video_id: str
    render_id: str


@dataclass(frozen=True)
class PipelineContext:
    """What the steps need but must not be saved with the state."""

    run_id: uuid.UUID
    llm: LLMClient
