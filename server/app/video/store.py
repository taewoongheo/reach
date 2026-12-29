"""Saved videos, with a history to undo and redo."""

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.tables import VideoRevisionRow, VideoRow
from app.video.document import VideoDocument

MAX_REVISIONS = 200


class VideoNotFound(Exception):
    pass


class VersionConflict(Exception):
    """The video changed after the version this edit was made on."""


@dataclass(frozen=True)
class Video:
    id: uuid.UUID
    run_id: uuid.UUID
    version: int
    document: VideoDocument
    can_undo: bool
    can_redo: bool


async def create(session: AsyncSession, run_id: uuid.UUID, document: VideoDocument) -> uuid.UUID:
    """Create the video of a run, or return the one an interrupted attempt already made."""
    existing = await session.scalar(select(VideoRow.id).where(VideoRow.run_id == run_id))
    if existing:
        return existing
    video = VideoRow(id=uuid.uuid4(), run_id=run_id)
    session.add(video)
    await session.flush()
    session.add(revision(video, document))
    return video.id


async def load(session: AsyncSession, video_id: uuid.UUID) -> Video:
    video = await session.get(VideoRow, video_id)
    if video is None:
        raise VideoNotFound
    return await _view(session, video)


async def save(
    session: AsyncSession, video_id: uuid.UUID, version: int, document: VideoDocument
) -> Video:
    """Add a revision after the current one. Whatever was undone before it is gone."""
    video = await _lock(session, video_id, version)
    await session.execute(
        delete(VideoRevisionRow).where(
            VideoRevisionRow.video_id == video_id,
            (VideoRevisionRow.number > video.revision)
            | (VideoRevisionRow.number <= video.revision + 1 - MAX_REVISIONS),
        )
    )
    video.revision += 1
    video.version += 1
    session.add(revision(video, document))
    await session.flush()
    return await _view(session, video)


async def undo(session: AsyncSession, video_id: uuid.UUID, version: int) -> Video:
    return await _step(session, video_id, version, -1)


async def redo(session: AsyncSession, video_id: uuid.UUID, version: int) -> Video:
    return await _step(session, video_id, version, +1)


async def _step(session: AsyncSession, video_id: uuid.UUID, version: int, by: int) -> Video:
    video = await _lock(session, video_id, version)
    first, last = await _revision_range(session, video_id)
    target = video.revision + by
    if first <= target <= last:
        video.revision = target
        video.version += 1
        await session.flush()
    return await _view(session, video)


async def _lock(session: AsyncSession, video_id: uuid.UUID, version: int) -> VideoRow:
    # Edits of one video run one after another. Without the lock, two edits made on the same
    # version could both pass the check below.
    video = await session.get(VideoRow, video_id, with_for_update=True, populate_existing=True)
    if video is None:
        raise VideoNotFound
    if video.version != version:
        raise VersionConflict
    return video


async def _view(session: AsyncSession, video: VideoRow) -> Video:
    current = await session.get_one(VideoRevisionRow, (video.id, video.revision))
    first, last = await _revision_range(session, video.id)
    return Video(
        id=video.id,
        run_id=video.run_id,
        version=video.version,
        document=VideoDocument.model_validate(current.document),
        can_undo=video.revision > first,
        can_redo=video.revision < last,
    )


async def _revision_range(session: AsyncSession, video_id: uuid.UUID) -> tuple[int, int]:
    first, last = (
        await session.execute(
            select(func.min(VideoRevisionRow.number), func.max(VideoRevisionRow.number)).where(
                VideoRevisionRow.video_id == video_id
            )
        )
    ).one()
    return first, last


def revision(video: VideoRow, document: VideoDocument) -> VideoRevisionRow:
    return VideoRevisionRow(
        video_id=video.id, number=video.revision, document=document.model_dump(mode="json")
    )
