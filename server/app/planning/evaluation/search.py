"""Measures how well a search finds what the script needs, to choose between the methods.

A case is a topic with the source it was taken from. The search gets the topic alone, just as in a
plan run. It is good when that source is among the first ones.
"""

import json
import random
import time
from pathlib import Path

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.together import together
from app.config import settings as app_settings
from app.db import SessionLocal
from app.engine.llm.client import LLMClient
from app.engine.llm.prompts import load_prompt
from app.planning.draft.settings import PlanSettings
from app.planning.draft.work import evidence
from app.planning.formats.schema import Format
from app.planning.references.searching import search
from app.tables import FactRow, SourceRow

PROMPTS = Path(__file__).parent / "prompts"
CASES = Path(__file__).parents[3] / "evaluations" / "search_cases.json"
METHODS: tuple[search.Method, ...] = ("embedding", "hybrid", "rerank")
CUTOFFS = (1, 3, 5, 10, 15)


class Case(BaseModel):
    topic: str
    source_url: str


class NamedTopic(BaseModel):
    topic: str | None


async def write_cases(llm: LLMClient, *, videos: int, papers: int) -> None:
    """Make new cases from random sources. The old ones are replaced."""
    async with SessionLocal() as session:
        sources = await _comparing(session, SourceRow.format_id.is_not(None), videos)
        sources += await _comparing(session, SourceRow.kind == "paper", papers)
    cases = await together([_write_case(llm, source) for source in sources], at_once=8)
    useful = [case for case in cases if case]
    if not useful:
        raise ValueError("no source compares two ways. Collect and read some before making cases")
    _save(useful)


async def measure(format: Format) -> dict[search.Method, dict[str, float]]:
    """For each method, the share of cases whose source is among the first k sources."""
    cases, study = _load(), format.study
    if study is None:
        raise ValueError(f"{format.name} does not look for a study")
    results = {}
    async with SessionLocal() as session:
        for method in METHODS:
            counts = {study.name: max(CUTOFFS)}
            settings = PlanSettings(study_method=method, search_counts=counts)
            began = time.perf_counter()
            places = [await _place_of_source(session, format, case, settings) for case in cases]
            seconds = (time.perf_counter() - began) / len(cases)
            recall = {
                f"recall@{k}": sum(place <= k for place in places) / len(places) for k in CUTOFFS
            }
            results[method] = recall | {"seconds": seconds}
    return results


async def _place_of_source(
    session: AsyncSession, format: Format, case: Case, settings: PlanSettings
) -> float:
    """Where the right source is, counted from 1."""
    found = await evidence.find_studies(session, format, case.topic, settings)
    right = await session.scalar(select(SourceRow.id).where(SourceRow.url == case.source_url))
    places = [place for place, source_id in enumerate(found, start=1) if source_id == right]
    return min(places, default=float("inf"))


async def _comparing(session: AsyncSession, condition, count: int) -> list[SourceRow]:
    has_facts = select(func.count()).where(FactRow.source_id == SourceRow.id).scalar_subquery() >= 4
    query = select(SourceRow).where(condition, has_facts).order_by(SourceRow.url)
    sources = list(await session.scalars(query))
    return random.sample(sources, k=min(count, len(sources)))


async def _write_case(llm: LLMClient, source: SourceRow) -> Case | None:
    named = await llm.ask(
        NamedTopic,
        purpose="name_topic",
        model=app_settings.reader_model,
        system=load_prompt(PROMPTS / "name_topic.md"),
        prompt=f"{source.title}\n\n{source.text}",
    )
    if named.topic is None:
        return None
    return Case(topic=named.topic, source_url=source.url)


def _load() -> list[Case]:
    return TypeAdapter(list[Case]).validate_json(CASES.read_text())


def _save(cases: list[Case]) -> None:
    CASES.parent.mkdir(exist_ok=True)
    texts = [case.model_dump() for case in cases]
    CASES.write_text(json.dumps(texts, indent=2, ensure_ascii=False) + "\n")
