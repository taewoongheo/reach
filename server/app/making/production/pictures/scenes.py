"""Make the picture or video of every scene."""

import asyncio
import hashlib
import math
import shutil
import uuid
from collections.abc import Awaitable, Iterable, Sequence
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import SessionLocal
from app.making.assets import files
from app.making.production.pictures import muse
from app.making.production.pictures.background import OUTPUT_TYPES, remove_background
from app.making.production.pictures.muse import Muse
from app.making.production.pictures.shots import LIT, Shot
from app.making.ten_days.schema import Slot
from app.tables import AssetRow, GenerationRow

# The whole body with every lit muscle in view. It is made first, and the other lit scenes copy the
# shape of the muscles from it. Otherwise each scene would paint them a little differently.
MUSCLE_GUIDE: Slot = "day10_payoff"

CHARACTER = ("turnaround.png", "face.png")
LIT_MUSCLES = ("muscles-1.webp", "muscles-2.webp")
CLOSING_FILES: dict[Slot, tuple[str, str]] = {
    "cta_follow": ("follow.webm", "video/webm"),
    "cta_start": ("start.png", "image/png"),
}


class SceneError(Exception):
    pass


async def make_scenes(
    run_id: uuid.UUID, shots: dict[Slot, Shot], seconds: dict[Slot, float]
) -> dict[Slot, uuid.UUID]:
    """Make all scenes at the same time, and return their files.

    Scenes that an earlier attempt finished are not made again. If there are lit scenes, the
    MUSCLE_GUIDE has to be one of them.
    """
    character = [reference(name) for name in CHARACTER]
    lit = character + [reference(name) for name in LIT_MUSCLES]

    async with muse.open_client() as client:

        async def make(slot: Slot, references: Sequence[Path]) -> GenerationRow:
            order = SceneOrder(run_id, slot, shots[slot], seconds[slot], Muse(client))
            return await order.fulfil(references)

        async def make_lit_scenes() -> list[GenerationRow]:
            if not LIT & set(shots):
                return []
            guide = await make(MUSCLE_GUIDE, lit)
            references = [*lit, uncut_picture(guide)]
            others: list[Slot] = [slot for slot in shots if slot in LIT and slot != MUSCLE_GUIDE]
            return [guide, *await finish_all(make(slot, references) for slot in others)]

        unlit = [make(slot, character) for slot in shots if slot not in LIT]
        lit_scenes, *unlit_scenes = await finish_all([make_lit_scenes(), *unlit])
    return {scene.slot: scene.asset_id for scene in [*lit_scenes, *unlit_scenes]}


async def finish_all(work: Iterable[Awaitable]) -> list:
    """Wait for everything, and only then complain about what failed.

    Stopping the others at the first failure would throw away pictures that are already paid for.
    """
    results = await asyncio.gather(*work, return_exceptions=True)
    problems = [str(result) for result in results if isinstance(result, Exception)]
    if problems:
        raise SceneError("\n".join(problems))
    return results


class SceneOrder:
    """One scene on its way from a prompt to a cut-out character."""

    def __init__(
        self, run_id: uuid.UUID, slot: Slot, shot: Shot, seconds: float, model: Muse
    ) -> None:
        self._run_id = run_id
        self._slot = slot
        self._shot = shot
        # A little longer than the scene, because the model takes whole seconds.
        self._seconds = min(max(math.ceil(seconds), muse.MIN_VIDEO_SECONDS), muse.MAX_VIDEO_SECONDS)
        self._muse = model

    async def fulfil(self, references: Sequence[Path]) -> GenerationRow:
        """Continue from the last thing that was written down."""
        scene = await self._open()
        try:
            if scene.source_asset_id is None:
                picture = await self._draw(scene, references)
                await self._save_source(scene, picture)
            if scene.asset_id is None:
                await self._save_cut_out(scene)
        except Exception as error:
            await self._change(scene, status="failed", error=str(error))
            raise SceneError(f"{self._slot}: {error}") from error
        return scene

    async def _open(self) -> GenerationRow:
        async with SessionLocal() as session:
            scene = await session.scalar(
                select(GenerationRow).where(
                    GenerationRow.run_id == self._run_id, GenerationRow.slot == self._slot
                )
            )
            if scene is None:
                is_image = self._shot.form == "image"
                scene = GenerationRow(
                    id=uuid.uuid4(),
                    run_id=self._run_id,
                    slot=self._slot,
                    kind=self._shot.form,
                    model=settings.muse_image_model if is_image else settings.muse_video_model,
                    prompt=self._shot.prompt,
                    cost_usd=0,
                )
                session.add(scene)
            scene.status = "succeeded" if scene.asset_id else "running"
            scene.error = None
            await session.commit()
            return scene

    async def _draw(self, scene: GenerationRow, references: Sequence[Path]) -> bytes:
        if self._shot.form == "image":
            return await self._muse.make_image(self._shot.prompt, references, self._shot.ratio)
        order_id = scene.order_id
        if order_id is None:
            order_id = await self._muse.order_video(
                self._shot.prompt, references, self._shot.ratio, self._seconds
            )
            # From here on the video is being made and paid for, whatever happens to this worker.
            await self._change(scene, order_id=order_id)
        try:
            return await self._muse.collect_video(order_id)
        except muse.VideoFailed:
            # Nothing will ever come from this order, so the next attempt needs a new one.
            await self._change(scene, order_id=None)
            raise

    async def _save_source(self, scene: GenerationRow, picture: bytes) -> None:
        is_image = self._shot.form == "image"
        cost = muse.IMAGE_USD if is_image else muse.VIDEO_USD_PER_SECOND * self._seconds
        content_type = "image/png" if is_image else "video/mp4"
        async with SessionLocal() as session:
            asset = await files.keep(session, picture, f"{self._slot} (원본)", content_type)
            # Together with the file, or a crash in between would have the scene paid for twice.
            await update_scene(session, scene, source_asset_id=asset.id, cost_usd=cost)
            await session.commit()

    async def _save_cut_out(self, scene: GenerationRow) -> None:
        asset_id = uuid.uuid4()
        with files.new_file(asset_id) as output:
            await remove_background(uncut_picture(scene), scene.kind, output)
            async with SessionLocal() as session:
                await files.add_row(session, asset_id, self._slot, OUTPUT_TYPES[scene.kind])
                await update_scene(session, scene, asset_id=asset_id, status="succeeded")
                await session.commit()

    async def _change(self, scene: GenerationRow, **values: object) -> None:
        async with SessionLocal() as session:
            await update_scene(session, scene, **values)
            await session.commit()


async def update_scene(session: AsyncSession, scene: GenerationRow, **values: object) -> None:
    """Change the row, and the copy that is worked with. The caller commits."""
    await session.execute(
        update(GenerationRow).where(GenerationRow.id == scene.id).values(**values)
    )
    for name, value in values.items():
        setattr(scene, name, value)


async def abandon(run_id: uuid.UUID) -> None:
    """Close what is left of a run that stopped, because its worker may have died on a scene."""
    async with SessionLocal() as session:
        await session.execute(
            update(GenerationRow)
            .where(GenerationRow.run_id == run_id, GenerationRow.status == "running")
            .values(status="cancelled")
        )
        await session.commit()


def uncut_picture(scene: GenerationRow) -> Path:
    """The picture of a scene that was drawn, still on its magenta background."""
    assert scene.source_asset_id
    return files.path_of(scene.source_asset_id)


async def closing_scenes() -> dict[Slot, uuid.UUID | None]:
    """The two last scenes. They are files on this computer, or None where one is missing."""
    return {slot: await _closing_scene(slot) for slot in CLOSING_FILES}


async def _closing_scene(slot: Slot) -> uuid.UUID | None:
    name, content_type = CLOSING_FILES[slot]
    path = settings.cta_dir / name
    if not path.exists():
        return None
    # The id comes from the content, so all episodes share one copy until the file changes.
    asset_id = uuid.uuid5(uuid.NAMESPACE_OID, hashlib.sha256(path.read_bytes()).hexdigest())
    async with SessionLocal() as session:
        # Two runs can get here at the same time. The second waits, and then finds the file.
        await session.execute(select(func.pg_advisory_xact_lock(asset_id.int % 2**63)))
        if await session.get(AssetRow, asset_id) is None:
            with files.new_file(asset_id) as copy:
                await asyncio.to_thread(shutil.copyfile, path, copy)
                await files.add_row(session, asset_id, slot, content_type)
                await session.commit()
    return asset_id


def reference(name: str) -> Path:
    path = settings.character_dir / name
    if not path.exists():
        raise SceneError(f"캐릭터 레퍼런스가 없습니다. {path}에 넣어 주세요")
    return path
