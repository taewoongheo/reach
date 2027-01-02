"""Measures how well a search finds what the script needs, to choose between the methods.

A case is a topic with the source it was taken from. The query is written from the topic alone,
without the source, just as in the plan loop. A search is good when facts of that source come up.
"""

import json
import random
import time
from pathlib import Path

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.together import together
from app.config import settings
from app.db import SessionLocal
from app.engine.llm.client import LLMClient
from app.engine.llm.prompts import load_prompt
from app.planning.formats.schema import Format
from app.planning.loop.work import evidence
from app.planning.references.searching import search
from app.tables import FactRow, SourceRow

PROMPTS = Path(__file__).parent / "prompts"
CASES = Path(__file__).parents[3] / "evaluations" / "search_cases.json"
METHODS: tuple[search.Method, ...] = ("embedding", "hybrid", "rerank")
CUTOFFS = (1, 5, 10, 20, 30)


class Case(BaseModel):
    topic: str
    query: str
    source_url: str


class NamedTopic(BaseModel):
    topic: str | None


async def write_cases(llm: LLMClient, format: Format, *, videos: int, papers: int) -> None:
    """Make new cases from random sources. The old ones are replaced."""
    async with SessionLocal() as session:
        sources = await _comparing(session, SourceRow.format_id.is_not(None), videos)
        sources += await _comparing(session, SourceRow.kind == "paper", papers)
    cases = await together([_write_case(llm, format, source) for source in sources], at_once=8)
    useful = [case for case in cases if case]
    if not useful:
        raise ValueError("no source compares two ways. Collect and read some before making cases")
    _save(useful)


async def rewrite_queries(llm: LLMClient, format: Format) -> None:
    """Ask for the queries of all cases again, to see what a change of the prompt does."""

    async def rewrite(case: Case) -> Case:
        return case.model_copy(update={"query": await _write_query(llm, format, case.topic)})

    _save(await together(map(rewrite, _load()), at_once=8))


async def measure() -> dict[search.Method, dict[str, float]]:
    """For each method, the share of cases whose source is among the first k facts."""
    cases = _load()
    results = {}
    async with SessionLocal() as session:
        for method in METHODS:
            began = time.perf_counter()
            places = [await _place_of_source(session, case, method) for case in cases]
            seconds = (time.perf_counter() - began) / len(cases)
            recall = {
                f"recall@{k}": sum(place <= k for place in places) / len(places) for k in CUTOFFS
            }
            results[method] = recall | {"seconds": seconds}
    return results


async def _place_of_source(session: AsyncSession, case: Case, method: search.Method) -> float:
    """Where the first fact of the right source is, counted from 1."""
    found = await search.find(
        session, case.query, library="facts", count=max(CUTOFFS), method=method
    )
    right = await session.scalar(select(SourceRow.id).where(SourceRow.url == case.source_url))
    places = [place for place, fact in enumerate(found, start=1) if fact.source_id == right]
    return min(places, default=float("inf"))


async def _comparing(session: AsyncSession, condition, count: int) -> list[SourceRow]:
    has_facts = select(func.count()).where(FactRow.source_id == SourceRow.id).scalar_subquery() >= 4
    query = select(SourceRow).where(condition, has_facts).order_by(SourceRow.url)
    sources = list(await session.scalars(query))
    return random.sample(sources, k=min(count, len(sources)))


async def _write_case(llm: LLMClient, format: Format, source: SourceRow) -> Case | None:
    named = await llm.ask(
        NamedTopic,
        purpose="name_topic",
        model=settings.reader_model,
        system=load_prompt(PROMPTS / "name_topic.md"),
        prompt=f"{source.title}\n\n{source.text}",
    )
    if named.topic is None:
        return None
    query = await _write_query(llm, format, named.topic)
    return Case(topic=named.topic, query=query, source_url=source.url)


async def _write_query(llm: LLMClient, format: Format, topic: str) -> str:
    """Only the query that looks for a study. For the others there is no right answer to find."""
    queries = await evidence.write_queries(llm, format, topic)
    return next(queries[search.name] for search in format.searches if search.one_source)


def _load() -> list[Case]:
    return TypeAdapter(list[Case]).validate_json(CASES.read_text())


def _save(cases: list[Case]) -> None:
    CASES.parent.mkdir(exist_ok=True)
    texts = [case.model_dump() for case in cases]
    CASES.write_text(json.dumps(texts, indent=2, ensure_ascii=False) + "\n")
