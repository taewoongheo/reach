"""What each step needs from the steps before it.

The pipeline takes it from its state. In an experiment a person gives it by hand, and the same
models say what is wrong with it.
"""

import uuid
from collections.abc import Mapping
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.planning.schema import Exercise, Plan, PlanDraft, Slot, StuckPoint, Violation
from app.production.narration import Narration
from app.production.scenes import MUSCLE_GUIDE
from app.production.shots import LIT, Shot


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


class SuggestStuckPointsInput(StepInput):
    exercise: Exercise


class WritePlanInput(StepInput):
    exercise: Exercise
    stuck_points: list[StuckPoint]
    chosen: int = Field(ge=0)
    # The rest is there only when a plan is written again.
    draft: PlanDraft | None = None
    violations: list[Violation] = []
    feedback: str | None = None
    writes: int = 0

    @model_validator(mode="after")
    def the_chosen_one_exists(self) -> Self:
        if self.chosen >= len(self.stuck_points):
            raise ValueError(f"chosen은 0부터 {len(self.stuck_points) - 1}까지입니다")
        return self


class CheckRulesInput(StepInput):
    plan: Plan


class ApprovePlanInput(StepInput):
    chosen: int


class MakeVoiceInput(StepInput):
    plan: Plan


class WriteShotsInput(StepInput):
    plan: Plan
    narration: Narration


class MakeAssetsInput(StepInput):
    """Only the scenes that are in `shots` are made, so one of them can be tried alone."""

    narration: Narration
    shots: dict[Slot, Shot]

    @model_validator(mode="after")
    def lit_scenes_have_their_guide(self) -> Self:
        if LIT & set(self.shots) and MUSCLE_GUIDE not in self.shots:
            raise ValueError(
                f"근육을 칠하는 장면은 {MUSCLE_GUIDE}를 보고 그리므로 함께 넣어야 합니다"
            )
        return self


class AssembleVideoInput(StepInput):
    plan: Plan
    narration: Narration
    shots: dict[Slot, Shot]
    assets: dict[Slot, uuid.UUID | None]


class RenderVideoInput(StepInput):
    video_id: uuid.UUID
