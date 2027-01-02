"""Finds what the script is made of: one query per search of the format, and what it brings."""

import uuid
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
from app.tables import SourceRow


async def write_queries(
    llm: LLMClient, format: Format, topic: str, *, step_id: uuid.UUID | None = None
) -> dict[str, str]:
    """One query for each search, by the name of the search."""
    queries = await llm.ask(
        _queries_for(format),
        purpose="write_queries",
        model=app_settings.planner_model,
        system=prompt("system"),
        prompt=prompt(
            "write_queries", topic=topic, searches="\n".join(map(_describe, format.searches))
        ),
        step_id=step_id,
    )
    return queries.model_dump()


async def find(
    session: AsyncSession,
    format: Format,
    format_id: uuid.UUID,
    queries: dict[str, str],
    settings: PlanSettings,
) -> list[Evidence]:
    """What every search brings, numbered through."""
    found: list[tuple[str, Found]] = []
    for one in format.searches:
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
            texts += await search.rest_of_sources(session, texts)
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


def _queries_for(format: Format) -> type[BaseModel]:
    fields: dict[str, Any] = {search.name: (str, ...) for search in format.searches}
    return create_model("Queries", **fields)


def _describe(search: Search) -> str:
    return f'- {search.name}: {search.wanted} For another topic: "{search.example}"'
