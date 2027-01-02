"""What the API takes and says about a plan run."""

import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.engine.runs.views import StepView
from app.planning.draft.settings import PlanSettings
from app.planning.draft.state import Evidence, JudgedTopic, Line, Material, Problem
from app.planning.formats.schema import Format
from app.tables import RunStatus


class PlanOptions(BaseModel):
    """What a person can change before a plan run starts."""

    defaults: PlanSettings
    format: Format


class PlanDecision(BaseModel):
    # The waiting step whose script was on the screen. A newer script needs its own decision.
    step_id: uuid.UUID
    action: Literal["approve", "revise", "another"]
    reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def says_why(self) -> Self:
        if self.action != "approve" and not (self.reason and self.reason.strip()):
            raise ValueError("이유를 적어 주세요")
        return self


class PlanRun(BaseModel):
    id: uuid.UUID
    status: RunStatus
    error: str | None
    created_at: datetime
    finished_at: datetime | None
    # Both are unknown until the run got that far.
    topic: str | None
    is_exploration: bool | None


class PlanRunDetail(PlanRun):
    """Everything the steps gave so far. What a later step replaced is in the log of that step."""

    settings: PlanSettings
    steps: list[StepView]
    format: Format | None
    materials: list[Material]
    judged: list[JudgedTopic]
    tried: list[str]
    queries: dict[str, str]
    evidence: list[Evidence]
    script: list[Line]
    labels: dict[str, str]
    problem: Problem | None
    # The content the approved script became.
    content_id: uuid.UUID | None
