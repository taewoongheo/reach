"""Finds the texts that fit a query best, in one of three ways.

- embedding: the texts whose meaning is closest.
- hybrid: also the texts that share the most words with the query. A text near the top of either
  list ends up near the top.
- rerank: the best of the hybrid search, read once more by a model that judges better but slower.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import TEXT, ColumnElement, Select, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession

from app.planning.formats.schema import Library
from app.planning.references.performance import performances
from app.planning.references.searching import embeddings
from app.tables import CommentRow, FactRow, SourceRow

Method = Literal["embedding", "hybrid", "rerank"]

# How many texts the two lists of a hybrid search, and the reranker, look at. More when more are
# asked for.
POOL = 150
# In "reciprocal rank fusion" a text gets 1 / (60 + its place) from each list. The 60 is from the
# paper that introduced it, and keeps the first place from counting much more than the second.
FUSION = 60


@dataclass(frozen=True)
class Found:
    id: uuid.UUID
    text: str
    source_id: uuid.UUID


async def find(
    session: AsyncSession,
    query: str,
    *,
    library: Library,
    count: int,
    method: Method = "embedding",
    format_id: uuid.UUID | None = None,
    hit_times: float | None = None,
) -> list[Found]:
    """The best texts first. `format_id` and `hit_times` narrow down where it looks."""
    texts = _texts_of(library)
    if format_id:
        texts = texts.where(SourceRow.format_id == format_id)
    if hit_times:
        results = performances().subquery()
        texts = texts.join(results, results.c.source_id == SourceRow.id)
        texts = texts.where(results.c.times_views >= hit_times)
    shelf = texts.subquery()

    [vector] = await embeddings.embed([query])
    by_meaning = shelf.c.embedding.cosine_distance(vector)
    if method == "embedding":
        return await _best(session, shelf, by_meaning, count)

    size = max(POOL, count)
    pool = _fuse(
        await _best(session, shelf, by_meaning, size),
        await _sharing_words(session, shelf, query, size),
    )
    if method == "rerank":
        pool = await _rerank(query, pool[:size])
    return pool[:count]


async def facts_of(session: AsyncSession, source_ids: Collection[uuid.UUID]) -> list[Found]:
    """Everything these sources say. A search finds only the facts that are close to its query."""
    rows = await session.execute(
        select(FactRow.id, FactRow.text, FactRow.source_id)
        .where(FactRow.source_id.in_(source_ids))
        .order_by(FactRow.source_id, FactRow.created_at, FactRow.id)
    )
    return [Found(*row) for row in rows]


def _texts_of(library: Library) -> Select[Any, Any, Any, Any]:
    match library:
        case "facts":
            row = FactRow
            columns = (FactRow.id, FactRow.text, FactRow.source_id, FactRow.embedding)
        case "comments":
            row = CommentRow
            columns = (CommentRow.id, CommentRow.text, CommentRow.source_id, CommentRow.embedding)
        case "hooks":
            return select(
                SourceRow.id,
                SourceRow.hook.label("text"),
                SourceRow.id.label("source_id"),
                SourceRow.hook_embedding.label("embedding"),
            ).where(SourceRow.hook.is_not(None))
    return select(*columns).join(SourceRow, SourceRow.id == row.source_id)


async def _best(
    session: AsyncSession, shelf: Any, order: ColumnElement, count: int, *conditions: ColumnElement
) -> list[Found]:
    query = select(shelf.c.id, shelf.c.text, shelf.c.source_id).where(*conditions)
    rows = await session.execute(query.order_by(order, shelf.c.id).limit(count))
    return [Found(*row) for row in rows]


async def _sharing_words(session: AsyncSession, shelf: Any, query: str, count: int) -> list[Found]:
    # PostgreSQL joins the words with "and", but hardly any text has all the words of a query.
    words = func.replace(func.plainto_tsquery("english", query).cast(TEXT), "&", "|").cast(TSQUERY)
    document = func.to_tsvector("english", shelf.c.text)
    rank = func.ts_rank_cd(document, words)
    return await _best(session, shelf, rank.desc(), count, document.op("@@")(words))


def _fuse(*rankings: list[Found]) -> list[Found]:
    scores: dict[Found, float] = {}
    for ranking in rankings:
        for place, found in enumerate(ranking, start=1):
            scores[found] = scores.get(found, 0) + 1 / (FUSION + place)
    return sorted(scores, key=scores.__getitem__, reverse=True)


async def _rerank(query: str, pool: list[Found]) -> list[Found]:
    scores = await embeddings.score(query, [found.text for found in pool])
    ranked = sorted(zip(scores, pool, strict=True), key=lambda pair: pair[0], reverse=True)
    return [found for _, found in ranked]
