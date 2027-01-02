"""What each step needs from the steps before it.

The pipeline takes it from its state. In an experiment a person gives it by hand, and the same
models say what is wrong with it.
"""

import uuid
from typing import Self

from pydantic import Field, model_validator

from app.engine.runs.step import StepInput
from app.making.production.pictures.scenes import MUSCLE_GUIDE
from app.making.production.pictures.shots import LIT, Shot
from app.making.production.voice.narration import Narration
from app.making.ten_days.schema import Exercise, Plan, PlanDraft, Slot, StuckPoint, Violation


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
