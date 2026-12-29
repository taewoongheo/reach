"""Requests for an mp4, and the work of making one."""

import asyncio
import uuid
from contextlib import suppress
from pathlib import Path

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import SessionLocal
from app.jobs import queue
from app.jobs.worker import JobHandler, Payload
from app.tables import RenderRow, RenderStatus
from app.video.document import VideoDocument
from app.video.renderer import render_mp4
from app.video.store import Video

JOB_KIND = "video.render"
SAVE_PROGRESS_SECONDS = 0.5

# Rendering uses every core it gets, so two at once would only take turns.
one_at_a_time = asyncio.Semaphore(1)


def output_path(render_id: uuid.UUID) -> Path:
    return settings.data_dir / "renders" / f"{render_id}.mp4"


def request(session: AsyncSession, video: Video) -> RenderRow:
    render = RenderRow(
        id=uuid.uuid4(),
        video_id=video.id,
        version=video.version,
        document=video.document.model_dump(mode="json"),
    )
    session.add(render)
    return render


def enqueue(session: AsyncSession, render: RenderRow) -> None:
    queue.enqueue(session, JOB_KIND, {"render_id": str(render.id)})


async def perform(render_id: uuid.UUID) -> None:
    async with one_at_a_time:
        await mark(render_id, "running")
        try:
            await _render(render_id)
        except asyncio.CancelledError:
            await mark(render_id, "cancelled")
            raise
        except Exception as error:
            await mark(render_id, "failed", str(error))
            raise
        await mark(render_id, "succeeded")


async def _render(render_id: uuid.UUID) -> None:
    async with SessionLocal() as session:
        render = await session.get_one(RenderRow, render_id)
    output = output_path(render_id)
    output.parent.mkdir(parents=True, exist_ok=True)

    progress = Progress(render_id)
    saving = asyncio.create_task(progress.keep_saving())
    try:
        document = VideoDocument.model_validate(render.document)
        await render_mp4(document, output, progress.update)
    finally:
        saving.cancel()
        with suppress(asyncio.CancelledError):
            await saving


class Progress:
    """The renderer reports every frame. The database gets the latest number twice a second."""

    def __init__(self, render_id: uuid.UUID) -> None:
        self._render_id = render_id
        self._latest = 0.0

    def update(self, value: float) -> None:
        self._latest = value

    async def keep_saving(self) -> None:
        saved = 0.0
        while True:
            await asyncio.sleep(SAVE_PROGRESS_SECONDS)
            if self._latest == saved:
                continue
            saved = self._latest
            async with SessionLocal() as session:
                await session.execute(
                    update(RenderRow).where(RenderRow.id == self._render_id).values(progress=saved)
                )
                await session.commit()


async def mark(render_id: uuid.UUID, status: RenderStatus, error: str | None = None) -> None:
    values = {
        "status": status,
        "error": error,
        "finished_at": None if status == "running" else func.now(),
    }
    if status == "succeeded":
        values["progress"] = 1.0
    async with SessionLocal() as session:
        await session.execute(update(RenderRow).where(RenderRow.id == render_id).values(values))
        await session.commit()


async def _run(payload: Payload) -> None:
    await perform(uuid.UUID(payload["render_id"]))


async def _on_failed(payload: Payload, reason: str) -> None:
    # Also reached when the worker died too often to record anything itself.
    await mark(uuid.UUID(payload["render_id"]), "failed", reason)


handler = JobHandler(_run, on_failed=_on_failed)
