import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import SessionDep
from app.pipeline import runs
from app.planning.schema import Exercise
from app.tables import ContentRow, RunStatus

router = APIRouter(prefix="/contents", tags=["contents"])

METRICS = {"views", "likes", "comments", "shares", "saves"}

# PostgreSQL's integer ends here. A larger number is a typo, and should be a 422 and not a crash.
Count = Annotated[int, Field(ge=0, le=2_147_483_647)]


def check_web_address(value: str) -> str:
    """Only http and https. A `javascript:` address would run as code when someone clicks it."""
    return str(HttpUrl(value))


WebAddress = Annotated[str, AfterValidator(check_web_address)]


class NewContent(BaseModel):
    exercise: Exercise
    scheduled_on: date | None = None


class ContentChanges(BaseModel):
    """Only the fields that are sent change. Sending null empties a field."""

    model_config = ConfigDict(extra="forbid")

    scheduled_on: date | None = None
    published_on: date | None = None
    published_url: WebAddress | None = None
    views: Count | None = None
    likes: Count | None = None
    comments: Count | None = None
    shares: Count | None = None
    saves: Count | None = None


class ContentRun(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: RunStatus
    created_at: datetime


class Content(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exercise: str
    scheduled_on: date | None
    published_on: date | None
    published_url: str | None
    views: int | None
    likes: int | None
    comments: int | None
    shares: int | None
    saves: int | None
    measured_at: datetime | None
    runs: list[ContentRun]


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
    day = func.coalesce(ContentRow.published_on, ContentRow.scheduled_on)
    query = select(ContentRow).where(day.between(start, end)).order_by(day, ContentRow.created_at)
    return await read(session, query)


@router.get("/undated")
async def list_undated_contents(session: SessionDep) -> list[Content]:
    """The newest contents that have no place on the calendar yet."""
    query = (
        select(ContentRow)
        .where(ContentRow.published_on.is_(None), ContentRow.scheduled_on.is_(None))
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
    changes = body.model_dump(exclude_unset=True)
    for name, value in changes.items():
        setattr(content, name, value)

    is_measured = any(getattr(content, name) is not None for name in METRICS)
    if METRICS & changes.keys():
        content.measured_at = datetime.now(UTC) if is_measured else None
    if (is_measured or content.published_url) and content.published_on is None:
        raise HTTPException(status_code=422, detail="주소나 성과를 적으려면 게시한 날이 필요합니다")
    await session.commit()
    return await read_one(session, content.id)


@router.delete("/{id}", status_code=204)
async def delete_content(content: ContentDep, session: SessionDep) -> None:
    """Take back a content that was added by mistake. One with work in it stays."""
    if await runs.exist_for(session, content.id):
        raise HTTPException(status_code=409, detail="제작 기록이 있는 콘텐츠는 지울 수 없습니다")
    await session.delete(content)
    await session.commit()


@router.post("/{id}/runs", status_code=201)
async def start_run(content: ContentDep, session: SessionDep) -> ContentRun:
    if await runs.exist_for(session, content.id, statuses=runs.ACTIVE):
        raise HTTPException(status_code=409, detail="이미 만들고 있는 콘텐츠입니다")
    run = await runs.start(session, content)
    await session.commit()
    await session.refresh(run)
    return ContentRun.model_validate(run)


async def read(session: AsyncSession, query: Select[tuple[ContentRow]]) -> list[Content]:
    # One more query brings the runs of all contents, instead of one query per content.
    rows = await session.scalars(query.options(selectinload(ContentRow.runs)))
    return [Content.model_validate(row) for row in rows]


async def read_one(session: AsyncSession, id: uuid.UUID) -> Content:
    [content] = await read(session, select(ContentRow).where(ContentRow.id == id))
    return content
