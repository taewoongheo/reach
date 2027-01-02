"""The formats for the dashboard: what each is made of, and the videos that show how it looks."""

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from app.db import SessionDep
from app.planning.formats import store
from app.planning.formats.schema import Format
from app.tables import SourceRow

router = APIRouter(prefix="/formats", tags=["formats"])

SHOWN_VIDEOS = 5


class FormatVideo(BaseModel):
    hook: str
    account: str | None
    views: int
    url: str


class FormatDetail(BaseModel):
    format: Format
    # How many of the collected videos are in this format, and the most watched of them.
    video_count: int
    videos: list[FormatVideo]


@router.get("")
async def list_formats(session: SessionDep) -> list[FormatDetail]:
    details = []
    for id, format in (await store.load_all(session)).items():
        of_format = SourceRow.format_id == id
        count = await session.scalar(select(func.count()).where(of_format))
        best = await session.execute(
            select(SourceRow.hook, SourceRow.account, SourceRow.views, SourceRow.url)
            .where(of_format, SourceRow.hook.is_not(None), SourceRow.views.is_not(None))
            .order_by(SourceRow.views.desc(), SourceRow.id)
            .limit(SHOWN_VIDEOS)
        )
        videos = [FormatVideo.model_validate(video, from_attributes=True) for video in best]
        details.append(FormatDetail(format=format, video_count=count or 0, videos=videos))
    return details
