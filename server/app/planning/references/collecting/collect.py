"""Brings in sources and comments from outside."""

import logging
from collections.abc import Iterable

import httpx
from sqlalchemy import Select, or_, select

from app.common.together import together
from app.db import SessionLocal
from app.planning.references.collecting import accounts, papers, store, tiktok
from app.planning.references.collecting.monid import MonidError
from app.planning.references.performance import performances
from app.tables import SourceRow

# How many accounts or videos are read at the same time.
AT_ONCE = 6

# Comments cost money, so only some posts are worth it.
FEWEST_COMMENTS = 10
HIT_TIMES = 2.0
REACTION_TIMES = 1.5

log = logging.getLogger(__name__)


async def collect_account(handle: str, *, pages: int, fresh: bool = False) -> None:
    posts = await tiktok.read_account(handle, pages=pages, fresh=fresh)
    for post in posts:
        async with SessionLocal() as session:
            await store.save_post(session, post, await _transcript_of(post))
            await session.commit()
    log.info("%s: %s posts", handle, len(posts))


async def collect_accounts(handles: Iterable[str], *, pages: int, fresh: bool = False) -> None:
    async def collect(handle: str) -> None:
        try:
            await collect_account(handle, pages=pages, fresh=fresh)
        except MonidError as error:
            # One account that is gone or private shouldn't stop the others.
            log.warning("could not read %s: %s", handle, error)

    await together(map(collect, dict.fromkeys(handles)), at_once=AT_ONCE)


async def collect_papers(queries: Iterable[str], *, limit: int) -> None:
    found = await papers.search(queries, limit=limit)
    async with SessionLocal() as session:
        for paper in found:
            await store.save_paper(session, paper)
        await session.commit()
    log.info("%s papers", len(found))


async def collect_comments() -> None:
    """Paid for, one call per video. What was paid for before is read from disk."""
    async with SessionLocal() as session:
        sources = list(await session.scalars(_worth_their_comments()))

    async def collect(source: SourceRow) -> None:
        try:
            comments = await tiktok.read_comments(source.url, source.account)
        except MonidError as error:
            log.warning("no comments of %s: %s", source.url, error)
            return
        async with SessionLocal() as session:
            await store.save_comments(session, source.id, comments)
            await session.commit()

    await together(map(collect, sources), at_once=AT_ONCE)
    log.info("comments of %s posts", len(sources))


def _worth_their_comments() -> Select[tuple[SourceRow]]:
    """Posts that people reacted to more than usual, and everything of the account we learn from."""
    results = performances().subquery()
    return (
        select(SourceRow)
        .outerjoin(results, results.c.source_id == SourceRow.id)
        .where(
            SourceRow.comments >= FEWEST_COMMENTS,
            or_(
                SourceRow.account == accounts.EXAMPLE,
                results.c.times_views >= HIT_TIMES,
                results.c.times_reactions >= REACTION_TIMES,
            ),
        )
    )


async def _transcript_of(post: tiktok.Post) -> str:
    try:
        return await tiktok.read_transcript(post)
    except httpx.HTTPError as error:
        log.warning("no subtitles of %s: %s", post.url, error)
        return ""
