"""Saves what was collected. Collecting the same thing again only brings its numbers up to date."""

import uuid
from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.references import embeddings
from app.references.papers import Paper
from app.references.tiktok import Comment, Post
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
    return await _save(
        session,
        changing=numbers,
        kind="slides" if post.is_slides else "video",
        url=post.url,
        title=post.caption,
        text=transcript,
        posted_at=post.posted_at,
        raw=post.raw,
        platform="tiktok",
        account=post.account,
    )


async def save_paper(session: AsyncSession, paper: Paper) -> uuid.UUID:
    return await _save(
        session,
        changing={},
        kind="paper",
        url=paper.url,
        title=paper.title,
        text=paper.abstract,
        posted_at=paper.published_at,
        raw={},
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


async def _save(session: AsyncSession, *, changing: dict[str, Any], **fixed: Any) -> uuid.UUID:
    row = insert(SourceRow).values(id=uuid.uuid4(), **fixed, **changing)
    saved = row.on_conflict_do_update(
        index_elements=[SourceRow.url],
        # Without anything to change there would be no row to return the id of.
        set_=changing or {"url": row.excluded.url},
    )
    return (await session.scalars(saved.returning(SourceRow.id))).one()
