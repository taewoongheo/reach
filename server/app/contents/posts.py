import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.contents.schema import Post, PostChanges, is_on
from app.db import SessionDep
from app.tables import PostRow

router = APIRouter(prefix="/posts", tags=["contents"])

METRICS = {"views", "likes", "comments", "shares", "saves"}


async def load_post(id: uuid.UUID, session: SessionDep) -> PostRow:
    """Load it for a change. The lock makes a second change wait until this one is saved."""
    post = await session.get(PostRow, id, with_for_update=True)
    if post is None:
        raise HTTPException(status_code=404, detail="게시물을 찾을 수 없습니다")
    return post


PostDep = Annotated[PostRow, Depends(load_post)]


@router.patch("/{id}")
async def change_post(body: PostChanges, post: PostDep, session: SessionDep) -> Post:
    changes = body.model_dump(exclude_unset=True)
    if "url" in changes and not is_on(post.platform, changes["url"]):
        raise HTTPException(status_code=422, detail=f"{post.platform} 주소가 아닙니다")
    for name, value in changes.items():
        setattr(post, name, value)
    if METRICS & changes.keys():
        is_measured = any(getattr(post, name) is not None for name in METRICS)
        post.measured_at = datetime.now(UTC) if is_measured else None
    await session.commit()
    return Post.model_validate(post)


@router.delete("/{id}", status_code=204)
async def delete_post(post: PostDep, session: SessionDep) -> None:
    """Take back a post that was written down by mistake."""
    await session.delete(post)
    await session.commit()
