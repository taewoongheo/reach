import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db import SessionDep
from app.making.video import store
from app.making.video.document import VideoDocument
from app.making.video.rendering import renders
from app.making.video.store import Video
from app.tables import RenderRow, RenderStatus, RunRow, VideoRow

router = APIRouter(tags=["video"])


class VideoView(BaseModel):
    id: uuid.UUID
    run_id: uuid.UUID
    version: int
    document: VideoDocument
    duration: int
    can_undo: bool
    can_redo: bool


class SaveVideo(BaseModel):
    # The version the edit was made on.
    version: int
    document: VideoDocument


class OnVersion(BaseModel):
    version: int


class RenderView(BaseModel):
    id: uuid.UUID
    video_id: uuid.UUID
    version: int
    status: RenderStatus
    progress: float
    error: str | None
    created_at: datetime
    finished_at: datetime | None


@router.get("/videos/{id}")
async def read_video(id: uuid.UUID, session: SessionDep) -> VideoView:
    return view(await load_video(id, session))


@router.put("/videos/{id}")
async def save_video(id: uuid.UUID, body: SaveVideo, session: SessionDep) -> VideoView:
    return await change(session, store.save(session, id, body.version, body.document))


@router.post("/videos/{id}/undo")
async def undo(id: uuid.UUID, body: OnVersion, session: SessionDep) -> VideoView:
    return await change(session, store.undo(session, id, body.version))


@router.post("/videos/{id}/redo")
async def redo(id: uuid.UUID, body: OnVersion, session: SessionDep) -> VideoView:
    return await change(session, store.redo(session, id, body.version))


async def load_video(id: uuid.UUID, session: SessionDep) -> Video:
    try:
        return await store.load(session, id)
    except store.VideoNotFound as error:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다") from error


VideoDep = Annotated[Video, Depends(load_video)]


@router.post("/videos/{id}/renders", status_code=202)
async def create_render(video: VideoDep, session: SessionDep) -> RenderView:
    """Make an mp4, or return the one that is already being made of the same version."""
    render = await renders.find_unfinished(session, video)
    if render is None:
        render = renders.request(session, video)
        renders.enqueue(session, render)
        await session.commit()
        await session.refresh(render)
    return RenderView.model_validate(render, from_attributes=True)


@router.get("/videos/{id}/renders")
async def list_renders(video: VideoDep, session: SessionDep) -> list[RenderView]:
    rows = await session.scalars(
        select(RenderRow)
        .where(RenderRow.video_id == video.id)
        .order_by(RenderRow.created_at.desc())
        .limit(20)
    )
    return [RenderView.model_validate(row, from_attributes=True) for row in rows]


@router.get("/renders/{id}/file")
async def read_render_file(id: uuid.UUID, session: SessionDep) -> FileResponse:
    render = await session.get(RenderRow, id)
    path = renders.output_path(id)
    if render is None or render.status != "succeeded" or not path.exists():
        raise HTTPException(status_code=404, detail="완성된 영상이 없습니다")
    runs = await session.scalars(
        select(RunRow)
        .join(VideoRow, VideoRow.run_id == RunRow.id)
        .where(VideoRow.id == render.video_id)
        .options(selectinload(RunRow.content))
    )
    # With a file name the answer is a download, so a link to it doesn't leave the page. A <video>
    # plays it all the same, and FileResponse answers the Range requests it needs to jump in time.
    name = f"10 {runs.one().exercise} days v{render.version}.mp4"
    return FileResponse(path, media_type="video/mp4", filename=name)


async def change(session: SessionDep, operation) -> VideoView:
    try:
        video = await operation
    except store.VideoNotFound as error:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다") from error
    except store.UnknownFile as error:
        raise HTTPException(
            status_code=422, detail="올린 적이 없는 파일을 쓰는 요소가 있습니다"
        ) from error
    except store.VersionConflict as error:
        raise HTTPException(
            status_code=409, detail="다른 곳에서 먼저 고쳤습니다. 최신 편집본을 불러오세요"
        ) from error
    await session.commit()
    return view(video)


def view(video: Video) -> VideoView:
    return VideoView(
        id=video.id,
        run_id=video.run_id,
        version=video.version,
        document=video.document,
        duration=video.document.duration,
        can_undo=video.can_undo,
        can_redo=video.can_redo,
    )
