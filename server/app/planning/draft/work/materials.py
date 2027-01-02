"""What a run begins with: facts and comments from videos that people reacted to."""

import uuid

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.planning.draft.settings import PlanSettings
from app.planning.draft.state import Material
from app.planning.references.performance import performances
from app.tables import CommentRow, FactRow, RunRow, SourceRow

# Only the comments of a video that most people agreed with.
TOP_COMMENTS = 3


async def has_to_explore(session: AsyncSession, run_id: uuid.UUID, every: int) -> bool:
    """Every so many runs it is time to explore."""
    this_run = select(RunRow.created_at).where(RunRow.id == run_id).scalar_subquery()
    plan_runs = select(func.count()).where(
        RunRow.settings.is_not(None), RunRow.created_at <= this_run
    )
    return (await session.scalars(plan_runs)).one() % every == 0


async def draw_proven(session: AsyncSession, settings: PlanSettings) -> list[Material]:
    """Facts from videos that got far more views than their account usually gets."""
    results = performances().subquery()
    is_hit = results.c.times_views >= settings.hit_times
    facts = await _draw_facts(session, results, is_hit, settings.material_count)
    return _numbered(facts)


async def draw_promising(session: AsyncSession, settings: PlanSettings) -> list[Material]:
    """Facts that few people saw but many of them liked, and what people say in comments."""
    results = performances().subquery()
    is_promising = (results.c.times_views < settings.hit_times) & (
        results.c.times_reactions >= settings.reaction_times
    )
    mix = settings.exploration
    facts = await _draw_facts(session, results, is_promising, mix.facts)
    return _numbered(facts + await _draw_comments(session, mix.comments))


async def _draw_facts(
    session: AsyncSession, results, condition: ColumnElement[bool], count: int
) -> list[tuple[str, str | None]]:
    query = (
        select(FactRow.text)
        .join(results, results.c.source_id == FactRow.source_id)
        .where(condition)
        .order_by(func.random())
        .limit(count)
    )
    return [(text, None) for text in await session.scalars(query)]


async def _draw_comments(session: AsyncSession, count: int) -> list[tuple[str, str | None]]:
    place = func.row_number().over(
        partition_by=CommentRow.source_id, order_by=(CommentRow.likes.desc(), CommentRow.id)
    )
    ranked = select(CommentRow.source_id, CommentRow.text, place.label("place")).subquery()
    query = (
        select(ranked.c.text, func.coalesce(SourceRow.hook, SourceRow.title))
        .join(SourceRow, SourceRow.id == ranked.c.source_id)
        .where(ranked.c.place <= TOP_COMMENTS)
        .order_by(func.random())
        .limit(count)
    )
    return [(text, about) for text, about in await session.execute(query)]


def _numbered(texts: list[tuple[str, str | None]]) -> list[Material]:
    return [
        Material(number=number, text=text, about=about)
        for number, (text, about) in enumerate(texts, start=1)
    ]
