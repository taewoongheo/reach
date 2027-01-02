"""Finds what a script is made of.

The study comes first, for every topic: without one that compares both sides there is no script.
Once a topic was picked, the other searches of the format bring the rest.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, create_model
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings as app_settings
from app.engine.llm.client import LLMClient
from app.planning.draft.prompts import prompt
from app.planning.draft.settings import PlanSettings
from app.planning.draft.state import Evidence
from app.planning.formats.schema import Format, Search
from app.planning.references.searching import search
from app.planning.references.searching.search import Found
from app.tables import SourceKind, SourceRow


@dataclass(frozen=True)
class Source:
    """Everything one source says. A study in it can be read from beginning to end."""

    id: uuid.UUID
    kind: SourceKind
    facts: list[str]


async def find_studies(
    session: AsyncSession, format: Format, topic: str, settings: PlanSettings
) -> list[uuid.UUID]:
    """The sources that may have what the topic needs, closest first."""
    study = format.study
    if study is None:
        return []
    facts = await search.find(
        session,
        study_query(study, topic),
        library=study.library,
        # One source can have many of the closest facts, so it takes more of them than sources.
        count=search.POOL,
        method=settings.study_method,
    )
    sources = list(dict.fromkeys(fact.source_id for fact in facts))
    return sources[: settings.search_counts.get(study.name, study.count)]


def study_query(study: Search, topic: str) -> str:
    """The topic in the words of a study. A query from the model finds no more than this one."""
    assert study.query is not None
    return study.query.replace("{topic}", topic)


async def read_sources(session: AsyncSession, source_ids: Sequence[uuid.UUID]) -> list[Source]:
    rows = await session.scalars(select(SourceRow).where(SourceRow.id.in_(source_ids)))
    kinds: dict[uuid.UUID, SourceKind] = {source.id: source.kind for source in rows}
    facts = await search.facts_of(session, source_ids)
    return [
        Source(id, kinds[id], [fact.text for fact in facts if fact.source_id == id])
        for id in source_ids
        if id in kinds
    ]


async def write_queries(
    llm: LLMClient, format: Format, topic: str, *, step_id: uuid.UUID | None = None
) -> dict[str, str]:
    """One query for each search, by the name of the search."""
    study = format.study
    known = {study.name: study_query(study, topic)} if study else {}
    unknown = [search for search in format.searches if search.name not in known]
    queries = await llm.ask(
        _queries_for(unknown),
        purpose="write_queries",
        model=app_settings.planner_model,
        system=prompt("system"),
        prompt=prompt("write_queries", topic=topic, searches="\n".join(map(_describe, unknown))),
        step_id=step_id,
    )
    return known | queries.model_dump()


async def find(
    session: AsyncSession,
    format: Format,
    format_id: uuid.UUID,
    queries: dict[str, str],
    settings: PlanSettings,
    *,
    study: uuid.UUID | None = None,
) -> list[Evidence]:
    """What every search brings, numbered through. Of the studies, only the chosen one."""
    found: list[tuple[str, Found]] = []
    for one in format.searches:
        if one == format.study:
            facts = await search.facts_of(session, [study]) if study else []
            found += [(one.name, fact) for fact in facts]
            continue
        texts = await search.find(
            session,
            queries[one.name],
            library=one.library,
            count=settings.search_counts.get(one.name, one.count),
            method=settings.search_method,
            format_id=format_id if one.same_format else None,
            hit_times=settings.hit_times if one.hits_only else None,
        )
        if one.one_source:
            # Who took part and what came out are separate facts of the same source.
            texts = await search.facts_of(session, {text.source_id for text in texts})
        found += [(one.name, text) for text in texts]
    return await _with_sources(session, format, found)


async def _with_sources(
    session: AsyncSession, format: Format, found: list[tuple[str, Found]]
) -> list[Evidence]:
    ids = {text.source_id for _, text in found}
    rows = await session.scalars(select(SourceRow).where(SourceRow.id.in_(ids)))
    sources = {source.id: source for source in rows}
    of_hooks = {search.name for search in format.searches if search.library == "hooks"}
    return [
        Evidence(
            number=number,
            search=name,
            text=text.text,
            source_id=text.source_id,
            source_kind=sources[text.source_id].kind,
            source_title=sources[text.source_id].title,
            source_url=sources[text.source_id].url,
            whole_text=sources[text.source_id].text if name in of_hooks else None,
        )
        for number, (name, text) in enumerate(found, start=1)
    ]


def _queries_for(searches: Sequence[Search]) -> type[BaseModel]:
    fields: dict[str, Any] = {search.name: (str, ...) for search in searches}
    return create_model("Queries", **fields)


def _describe(search: Search) -> str:
    return f'- {search.name}: {search.wanted} For another topic: "{search.example}"'
