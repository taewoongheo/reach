"""Saves what was collected. Collecting the same thing again only brings its numbers up to date."""

import uuid
from collections.abc import Iterable
from typing import Any

from sqlalchemy import case, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.planning.references.collecting.papers import Paper
from app.planning.references.collecting.tiktok import Comment, Post
from app.planning.references.searching import embeddings
from app.tables import CommentRow, SourceRow


async def save_post(session: AsyncSession, post: Post, transcript: str) -> uuid.UUID:
    numbers = {
        "views": post.views,
        "likes": post.likes,
        "saves": post.saves,
        "shares": post.shares,
        "comments": post.comments,
        "measured_at": post.measured_at,
    }
    mended = {}
    if transcript:
        # The subtitles were out of reach the last time. With them, it has to be read once more.
        had_none = SourceRow.text == ""
        mended = {
            "text": case((had_none, transcript), else_=SourceRow.text),
            "read_at": case((had_none, None), else_=SourceRow.read_at),
        }
    return await _save(
        session,
        {
            "kind": "slides" if post.is_slides else "video",
            "url": post.url,
            "title": post.caption,
            "text": transcript,
            "posted_at": post.posted_at,
            "raw": post.raw,
            "platform": "tiktok",
            "account": post.account,
            **numbers,
        },
        changing=numbers | mended,
    )


async def save_paper(session: AsyncSession, paper: Paper) -> uuid.UUID:
    return await _save(
        session,
        {
            "kind": "paper",
            "url": paper.url,
            "title": paper.title,
            "text": paper.abstract,
            "posted_at": paper.published_at,
            "raw": {},
        },
        changing={"posted_at": paper.published_at},
    )


async def save_comments(
    session: AsyncSession, source_id: uuid.UUID, comments: Iterable[Comment]
) -> None:
    saved = await session.execute(
        select(CommentRow.external_id, CommentRow.text).where(CommentRow.source_id == source_id)
    )
    known = {value for row in saved for value in row}
    new = []
    for comment in comments:
        # People copy the comment that got the most likes.
        if known.isdisjoint((comment.id, comment.text)):
            new.append(comment)
            known.add(comment.text)
    vectors = await embeddings.embed([comment.text for comment in new])
    session.add_all(
        CommentRow(
            source_id=source_id,
            external_id=comment.id,
            text=comment.text,
            likes=comment.likes,
            embedding=vector,
        )
        for comment, vector in zip(new, vectors, strict=True)
    )
    await session.flush()


async def _save(
    session: AsyncSession, values: dict[str, Any], *, changing: dict[str, Any]
) -> uuid.UUID:
    """Add a source, or change only these values when it is there already."""
    row = insert(SourceRow).values(id=uuid.uuid4(), **values)
    saved = row.on_conflict_do_update(index_elements=[SourceRow.url], set_=changing)
    return (await session.scalars(saved.returning(SourceRow.id))).one()
