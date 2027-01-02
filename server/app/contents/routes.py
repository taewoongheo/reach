import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.contents.schema import Content, ContentChanges, ContentRun, NewContent, NewPosts
from app.db import SessionDep
from app.engine.runs import store as runs
from app.tables import ContentRow, PlanRow, PostRow

router = APIRouter(prefix="/contents", tags=["contents"])

first_posted_on = (
    select(func.min(PostRow.published_on))
    .where(PostRow.content_id == ContentRow.id)
    .scalar_subquery()
)
day_on_calendar = func.coalesce(first_posted_on, ContentRow.scheduled_on)


async def load_content(id: uuid.UUID, session: SessionDep) -> ContentRow:
    """Load it for a change. The lock makes a second change wait until this one is saved."""
    content = await session.scalar(select(ContentRow).where(ContentRow.id == id).with_for_update())
    if content is None:
        raise HTTPException(status_code=404, detail="콘텐츠를 찾을 수 없습니다")
    return content


ContentDep = Annotated[ContentRow, Depends(load_content)]


@router.get("")
async def list_contents(start: date, end: date, session: SessionDep) -> list[Content]:
    """What is on the calendar from `start` to `end`, both included."""
    query = (
        select(ContentRow)
        .where(day_on_calendar.between(start, end))
        .order_by(day_on_calendar, ContentRow.created_at)
    )
    return await read(session, query)


@router.get("/undated")
async def list_undated_contents(session: SessionDep) -> list[Content]:
    """The newest contents that have no place on the calendar yet."""
    query = (
        select(ContentRow)
        .where(day_on_calendar.is_(None))
        .order_by(ContentRow.created_at.desc())
        .limit(50)
    )
    return await read(session, query)


@router.post("", status_code=201)
async def create_content(body: NewContent, session: SessionDep) -> Content:
    content = ContentRow(id=uuid.uuid4(), **body.model_dump())
    session.add(content)
    await session.commit()
    return await read_one(session, content.id)


@router.patch("/{id}")
async def change_content(body: ContentChanges, content: ContentDep, session: SessionDep) -> Content:
    content.scheduled_on = body.scheduled_on
    await session.commit()
    return await read_one(session, content.id)


@router.delete("/{id}", status_code=204)
async def delete_content(content: ContentDep, session: SessionDep) -> None:
    """Take back a content that was added by mistake. One with work in it stays."""
    if await runs.exist_for(session, content.id):
        raise HTTPException(status_code=409, detail="제작 기록이 있는 콘텐츠는 지울 수 없습니다")
    if await session.scalar(select(PlanRow.id).where(PlanRow.content_id == content.id)):
        raise HTTPException(status_code=409, detail="승인한 기획이 있는 콘텐츠는 지울 수 없습니다")
    if await session.scalar(select(PostRow.id).where(PostRow.content_id == content.id).limit(1)):
        raise HTTPException(status_code=409, detail="게시한 콘텐츠는 지울 수 없습니다")
    await session.delete(content)
    await session.commit()


@router.post("/{id}/runs", status_code=201)
async def start_run(content: ContentDep, session: SessionDep) -> ContentRun:
    if content.exercise is None:
        detail = "기획으로 만든 콘텐츠는 아직 영상을 자동으로 만들 수 없습니다"
        raise HTTPException(status_code=409, detail=detail)
    if await runs.exist_for(session, content.id, statuses=runs.ACTIVE):
        raise HTTPException(status_code=409, detail="이미 만들고 있는 콘텐츠입니다")
    run = await runs.start(session, content)
    await session.commit()
    await session.refresh(run)
    return ContentRun.model_validate(run)


@router.post("/{id}/posts", status_code=201)
async def add_posts(body: NewPosts, content: ContentDep, session: SessionDep) -> Content:
    """Write down where a content was posted. From then on it is no longer in production."""
    for link in body.links:
        session.add(PostRow(content_id=content.id, published_on=body.published_on, **dict(link)))
    try:
        await session.commit()
    except IntegrityError as error:
        raise HTTPException(status_code=409, detail="이미 등록한 플랫폼입니다") from error
    return await read_one(session, content.id)


async def read(session: AsyncSession, query: Select[tuple[ContentRow]]) -> list[Content]:
    # Three more queries bring the rest of all contents, instead of three per content.
    rest = (ContentRow.runs, ContentRow.posts, ContentRow.plan)
    rows = await session.scalars(query.options(*map(selectinload, rest)))
    return [Content.model_validate(row) for row in rows]


async def read_one(session: AsyncSession, id: uuid.UUID) -> Content:
    [content] = await read(session, select(ContentRow).where(ContentRow.id == id))
    return content
