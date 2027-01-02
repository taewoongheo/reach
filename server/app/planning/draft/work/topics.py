"""Turns materials into topics, and finds the topic that fits the format best."""

import random
import uuid
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, conlist, create_model
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.engine.llm.client import LLMClient
from app.planning.draft.prompts import numbered, prompt, quoted
from app.planning.draft.state import Answer, Candidate, JudgedTopic, Material
from app.planning.formats.schema import Format
from app.tables import PlanRow, RunRow, RunStepRow


class Proposal(BaseModel):
    topics: list[Candidate]


class GivenAnswer(BaseModel):
    # The reason comes first, so that the answer follows from it.
    reason: str
    yes: bool


class Judgement(BaseModel):
    """The model gets a stricter version of this, with the number of topics and questions."""

    # For each topic, the answer to every question.
    topics: list[list[GivenAnswer]]


async def had_their_turn(session: AsyncSession, newest: int) -> list[str]:
    """The topics of the newest approved plans, and those of every run that waits for a person."""
    approved = select(PlanRow.topic).order_by(PlanRow.created_at.desc()).limit(newest)
    waiting = (
        select(RunStepRow.output["topic"]["topic"].astext)
        .join(RunRow, RunRow.id == RunStepRow.run_id)
        .where(RunRow.status == "waiting", RunStepRow.name == "pick_topic")
    )
    return [*await session.scalars(approved), *await session.scalars(waiting)]


async def propose(
    llm: LLMClient,
    format: Format,
    materials: Sequence[Material],
    *,
    avoid: Sequence[str],
    invent: int = 0,
    step_id: uuid.UUID | None = None,
) -> list[Candidate]:
    """`avoid` has the topics that had their turn. `invent` asks for topics without a material."""
    request = prompt(
        "propose_topics",
        topic_shape=format.topic_shape,
        materials="\n".join(map(_describe, materials)),
        avoid="\n".join(f"- {topic}" for topic in avoid) or "None yet.",
    )
    if invent:
        request += prompt("invent_topics", count=str(invent))
    proposal = await llm.ask(
        Proposal,
        purpose="propose_topics",
        model=settings.planner_model,
        system=prompt("system"),
        prompt=request,
        step_id=step_id,
    )
    # A topic is known by its name from here on, so there can't be two with the same.
    return list({candidate.topic: candidate for candidate in proposal.topics}.values())


async def judge(
    llm: LLMClient,
    format: Format,
    candidates: Sequence[Candidate],
    materials: Sequence[Material],
    *,
    step_id: uuid.UUID | None = None,
) -> list[JudgedTopic]:
    """Answer every question of the format about every topic."""
    questions = format.questions
    texts = {material.number: material.text for material in materials}
    judgement = await llm.ask(
        _judgement_about(len(candidates), len(questions)),
        purpose="judge_topics",
        model=settings.planner_model,
        system=prompt("system"),
        prompt=prompt(
            "judge_topics",
            topics=numbered([_with_materials(candidate, texts) for candidate in candidates]),
            questions=numbered([question.text for question in questions]),
        ),
        step_id=step_id,
    )
    return [
        JudgedTopic(
            **candidate.model_dump(),
            answers=[
                Answer(
                    question=question.text,
                    required=question.required,
                    yes=given.yes,
                    reason=given.reason,
                )
                for question, given in zip(questions, answers, strict=True)
            ],
        )
        for candidate, answers in zip(candidates, judgement.topics, strict=True)
    ]


def rank(judged: Sequence[JudgedTopic]) -> list[JudgedTopic]:
    """The topics that can be used, best first. Equal ones are in random order.

    When every topic fails a required question, the one that comes closest is used.
    """
    shuffled = random.sample(judged, k=len(judged))
    passing = [topic for topic in shuffled if topic.passes]
    if passing:
        return sorted(passing, key=lambda topic: topic.points, reverse=True)
    closest = max(shuffled, key=lambda topic: sum(answer.yes for answer in topic.answers))
    return [closest]


def _judgement_about(topics: int, questions: int) -> type[Judgement]:
    """An answer that leaves out a topic or a question doesn't fit, and is asked for again."""
    answers = conlist(GivenAnswer, min_length=questions, max_length=questions)
    of_all_topics = conlist(answers, min_length=topics, max_length=topics)
    return create_model("Judgement", __base__=Judgement, topics=(of_all_topics, ...))


def _with_materials(candidate: Candidate, texts: Mapping[int, str]) -> str:
    known = [texts[number] for number in candidate.materials if number in texts]
    return "\n".join([candidate.topic, *(f"   - {quoted(text)}" for text in known)])


def _describe(material: Material) -> str:
    if material.about:
        comment, video = quoted(material.text), quoted(material.about)
        return f"{material.number}. A comment: {comment} (on a video: {video})"
    return f"{material.number}. {quoted(material.text)}"
