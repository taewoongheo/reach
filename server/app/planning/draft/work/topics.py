"""Turns materials into topics, and finds the topic that fits the format best."""

import random
import uuid
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, Field, conlist, create_model
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.together import together
from app.config import settings
from app.engine.llm.client import LLMClient
from app.planning.draft.prompts import numbered, prompt, quoted
from app.planning.draft.state import Answer, Candidate, JudgedTopic, Material
from app.planning.draft.work.evidence import Source
from app.planning.formats.schema import Format
from app.tables import PlanRow, RunRow, RunStepRow

# How many topics are judged at the same time.
JUDGES = 8


class Proposal(BaseModel):
    topics: list[Candidate]


class GivenAnswer(BaseModel):
    # The reason comes first, so that the answer follows from it.
    reason: str
    yes: bool


class GivenStudy(BaseModel):
    reason: str
    # The number of the source, counted from 1.
    source: int | None


class Judgement(BaseModel):
    """The model gets a stricter version of this, with the number of questions and sources."""

    # Comes first, because some of the questions are about it.
    study: GivenStudy
    answers: list[GivenAnswer]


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
    proposed = {candidate.topic: candidate for candidate in proposal.topics}
    return [candidate for topic, candidate in proposed.items() if topic not in avoid]


async def judge(
    llm: LLMClient,
    format: Format,
    candidates: Sequence[Candidate],
    sources: Mapping[str, Sequence[Source]],
    *,
    step_id: uuid.UUID | None = None,
) -> list[JudgedTopic]:
    """Answer every question of the format about every topic, and choose its study.

    `sources` has what was found for each topic. Each one is judged on its own, which is quicker
    than all in one answer, and keeps the studies of one topic away from the others.
    """
    return await together(
        (
            _judge_one(llm, format, candidate, sources.get(candidate.topic, []), step_id)
            for candidate in candidates
        ),
        at_once=JUDGES,
    )


async def _judge_one(
    llm: LLMClient,
    format: Format,
    candidate: Candidate,
    sources: Sequence[Source],
    step_id: uuid.UUID | None,
) -> JudgedTopic:
    questions, wanted = format.questions, format.study
    judgement = await llm.ask(
        _judgement_about(len(questions), len(sources)),
        purpose="judge_topics",
        model=settings.planner_model,
        system=prompt("system"),
        prompt=prompt(
            "judge_topics",
            topic=candidate.topic,
            wanted=wanted.wanted if wanted else "Nothing. `source` is null.",
            questions=numbered([question.text for question in questions]),
            sources="\n\n".join(map(_describe_source, range(1, len(sources) + 1), sources)),
        ),
        step_id=step_id,
    )
    answers = [
        Answer(
            question=question.text,
            required=question.required,
            yes=given.yes,
            reason=given.reason,
        )
        for question, given in zip(questions, judgement.answers, strict=True)
    ]
    number = judgement.study.source
    if wanted:
        # To a person this is one more question that rules a topic out.
        answers.insert(
            0,
            Answer(
                question=wanted.wanted,
                required=True,
                yes=number is not None,
                reason=judgement.study.reason,
            ),
        )
    return JudgedTopic(
        **candidate.model_dump(),
        answers=answers,
        study=sources[number - 1].id if wanted and number else None,
    )


def rank(judged: Sequence[JudgedTopic]) -> list[JudgedTopic]:
    """The topics that can be used, best first. Equal ones are in random order."""
    passing = [topic for topic in judged if topic.passes]
    shuffled = random.sample(passing, k=len(passing))
    return sorted(shuffled, key=lambda topic: topic.points, reverse=True)


def _judgement_about(questions: int, sources: int) -> type[Judgement]:
    """An answer that leaves out a question, or names a source that isn't there, is asked again."""
    answers = conlist(GivenAnswer, min_length=questions, max_length=questions)
    study = create_model(
        "GivenStudy", __base__=GivenStudy, source=(int | None, Field(ge=1, le=sources))
    )
    return create_model("Judgement", __base__=Judgement, study=(study, ...), answers=(answers, ...))


def _describe_source(number: int, source: Source) -> str:
    facts = "\n".join(f"- {quoted(fact)}" for fact in source.facts)
    return f"### Source {number}, a {source.kind}\n{facts}"


def _describe(material: Material) -> str:
    if material.about:
        comment, video = quoted(material.text), quoted(material.about)
        return f"{material.number}. A comment: {comment} (on a video: {video})"
    return f"{material.number}. {quoted(material.text)}"
