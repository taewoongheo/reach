"""Saved videos, with a history to undo and redo."""

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.making.video.document import VideoDocument
from app.tables import AssetRow, VideoRevisionRow, VideoRow

MAX_REVISIONS = 200


class VideoNotFound(Exception):
    pass


class UnknownFile(Exception):
    """A layer shows a file that was never uploaded, or one of another kind."""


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
    # One statement, so the document is never paired with the version of another moment.
    query = (
        select(VideoRow, VideoRevisionRow.document)
        .join(
            VideoRevisionRow,
            (VideoRevisionRow.video_id == VideoRow.id)
            & (VideoRevisionRow.number == VideoRow.revision),
        )
        .where(VideoRow.id == video_id)
        .execution_options(populate_existing=True)
    )
    found = (await session.execute(query)).one_or_none()
    if found is None:
        raise VideoNotFound
    video, document = found
    first, last = await _revision_range(session, video_id)
    return Video(
        id=video.id,
        run_id=video.run_id,
        version=video.version,
        document=VideoDocument.model_validate(document),
        can_undo=video.revision > first,
        can_redo=video.revision < last,
    )


async def save(
    session: AsyncSession, video_id: uuid.UUID, version: int, document: VideoDocument
) -> Video:
    """Add a revision after the current one. Whatever was undone before it is gone."""
    await _check_files(session, document)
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
    return await load(session, video_id)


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
    return await load(session, video_id)


async def _check_files(session: AsyncSession, document: VideoDocument) -> None:
    ids = {id for id, _ in document.files}
    uploaded = await session.execute(select(AssetRow.id, AssetRow.kind).where(AssetRow.id.in_(ids)))
    if not document.files <= {tuple(row) for row in uploaded}:
        raise UnknownFile


async def _lock(session: AsyncSession, video_id: uuid.UUID, version: int) -> VideoRow:
    # Edits of one video run one after another. Without the lock, two edits made on the same
    # version could both pass the check below.
    video = await session.get(VideoRow, video_id, with_for_update=True, populate_existing=True)
    if video is None:
        raise VideoNotFound
    if video.version != version:
        raise VersionConflict
    return video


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
