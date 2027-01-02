"""What the steps of a plan run hand to each other."""

import uuid
from typing import Any, Literal, TypedDict

from pydantic import BaseModel

from app.tables import SourceKind

PlanStepName = Literal[
    "pick_format",
    "draw_materials",
    "propose_topics",
    "find_studies",
    "judge_topics",
    "pick_topic",
    "write_queries",
    "find_evidence",
    "write_script",
    "check_script",
    "approve_script",
    "save_plan",
]


class Material(BaseModel):
    """Something a topic can come from."""

    number: int
    text: str
    # For a comment: what the video it was written under is about.
    about: str | None = None


class Candidate(BaseModel):
    topic: str
    # The numbers of the materials it came from. Empty when the model made it up.
    materials: list[int]


class Answer(BaseModel):
    question: str
    required: bool
    yes: bool
    reason: str


class JudgedTopic(Candidate):
    answers: list[Answer]
    # The source its script is made from.
    study: uuid.UUID | None = None

    @property
    def passes(self) -> bool:
        return all(answer.yes for answer in self.answers if answer.required)

    @property
    def points(self) -> int:
        return sum(answer.yes for answer in self.answers if not answer.required)


class Evidence(BaseModel):
    """A text that was found for the script, and where it is from."""

    number: int
    # The search that found it.
    search: str
    text: str
    source_id: uuid.UUID
    source_kind: SourceKind
    source_title: str
    source_url: str
    # For the first line of a video: everything that is said in it, to see how it goes on.
    whole_text: str | None = None


class Line(BaseModel):
    slot: str
    text: str
    # The numbers of the evidence it was made from.
    evidence: list[int]


class Problem(BaseModel):
    """Why a script can't be used."""

    # Writing it again can help, or the topic has to go because nothing was found for it.
    can_be_fixed: bool
    message: str


class PlanState(TypedDict, total=False):
    """LangGraph saves it after every step, as plain JSON. The models above give it its shape."""

    settings: dict[str, Any]
    format_id: str
    format: dict[str, Any]
    is_exploration: bool
    materials: list[dict[str, Any]]
    # How many times materials were drawn since a person last looked at a script.
    draws: int
    candidates: list[dict[str, Any]]
    # For each topic, the sources that may hold a study about it, closest first.
    sources: dict[str, list[str]]
    # Every topic with its answers, and the good ones that wait for their turn, best first.
    judged: list[dict[str, Any]]
    waiting: list[dict[str, Any]]
    # The topics of this run that can't be made, so that they aren't proposed again.
    ruled_out: list[str]
    topic: dict[str, Any]
    # The topics this run has already taken on, the current one included.
    tried: list[str]
    queries: dict[str, str]
    evidence: list[dict[str, Any]]
    script: list[dict[str, Any]] | None
    labels: dict[str, str]
    # What the writer couldn't find.
    missing: str | None
    # The same for how many times the script was written.
    writes: int
    problem: dict[str, Any] | None
    action: Literal["approve", "revise", "another"]
    feedback: str | None
    content_id: str
