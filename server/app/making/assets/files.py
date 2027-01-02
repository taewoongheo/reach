"""Uploaded files: where they are kept and what is inside them."""

import asyncio
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.process import run_process
from app.config import settings
from app.tables import AssetKind, AssetRow

MAX_BYTES = 500 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
THUMBNAIL_WIDTH = 320

# What browsers can show, and so what the renderer can draw. An SVG is not here: it can contain
# scripts, which would run with the rights of this API when someone opens the file.
KINDS: dict[str, AssetKind] = {
    "image/png": "image",
    "image/jpeg": "image",
    "image/webp": "image",
    "video/mp4": "video",
    "video/webm": "video",
    "audio/mpeg": "audio",
    "audio/mp4": "audio",
    "audio/x-m4a": "audio",
    "audio/wav": "audio",
    "audio/x-wav": "audio",
}

# The names ffprobe has for the insides of these files.
MP4 = "mov,mp4,m4a,3gp,3g2,mj2"
FORMATS: dict[AssetKind, set[str]] = {
    "image": {"png_pipe", "jpeg_pipe", "webp_pipe"},
    "video": {MP4, "matroska,webm"},
    "audio": {MP4, "mp3", "wav"},
}


class BadFile(Exception):
    pass


@dataclass(frozen=True)
class MediaInfo:
    width: int | None
    height: int | None
    duration_seconds: float | None


def path_of(asset_id: uuid.UUID) -> Path:
    # Named by us, never by the uploader, whose name could point outside the folder.
    return settings.data_dir / "assets" / str(asset_id)


async def store(session: AsyncSession, upload: UploadFile) -> AssetRow:
    """Save an upload. The caller commits."""
    content_type = upload.content_type or ""
    if content_type not in KINDS:
        raise BadFile("PNG, JPEG, WebP, MP4, WebM, MP3, M4A, WAV 파일만 올릴 수 있습니다")
    asset_id = uuid.uuid4()
    with new_file(asset_id) as path:
        await _write(upload, path)
        return await add_row(session, asset_id, upload.filename or "파일", content_type)


async def keep(
    session: AsyncSession,
    data: bytes,
    name: str,
    content_type: str,
    asset_id: uuid.UUID | None = None,
) -> AssetRow:
    """Save a file that the app made or downloaded itself. The caller commits."""
    asset_id = asset_id or uuid.uuid4()
    with new_file(asset_id) as path:
        await asyncio.to_thread(path.write_bytes, data)
        return await add_row(session, asset_id, name, content_type)


@contextmanager
def new_file(asset_id: uuid.UUID) -> Iterator[Path]:
    """The place for a new file. Nothing stays there when the block fails."""
    path = path_of(asset_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        yield path
    except BaseException:
        path.unlink(missing_ok=True)
        raise


async def add_row(
    session: AsyncSession, asset_id: uuid.UUID, name: str, content_type: str
) -> AssetRow:
    """Make a file that is already in its place known to the database."""
    kind = KINDS[content_type]
    info = await inspect(path_of(asset_id), kind)
    asset = AssetRow(
        id=asset_id,
        name=name[:120],
        kind=kind,
        content_type=content_type,
        width=info.width,
        height=info.height,
        duration_seconds=info.duration_seconds,
    )
    session.add(asset)
    return asset


async def thumbnail(asset: AssetRow) -> Path:
    """A small picture of an image or of the first frame of a video, made when first asked for."""
    path = settings.data_dir / "thumbnails" / f"{asset.id}.png"
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    # Only this decoder reads the transparency of a WebM.
    decoder = ["-c:v", "libvpx-vp9"] if asset.content_type == "video/webm" else []
    unfinished = path.with_name(f"{uuid.uuid4()}.png")
    try:
        result = await run_process(
            [
                *("ffmpeg", "-v", "error", *decoder, "-i", str(path_of(asset.id))),
                *("-vf", f"scale={THUMBNAIL_WIDTH}:-2", "-frames:v", "1", str(unfinished)),
            ],
            timeout=30,
        )
        if result.exit_code != 0:
            raise BadFile("미리보기를 만들 수 없는 파일입니다")
        # Renamed when it is whole, so a second request never reads half a picture.
        unfinished.replace(path)
    finally:
        unfinished.unlink(missing_ok=True)
    return path


async def _write(upload: UploadFile, path: Path) -> None:
    size = 0
    with path.open("wb") as file:
        while chunk := await upload.read(CHUNK_BYTES):
            size += len(chunk)
            if size > MAX_BYTES:
                raise BadFile("파일이 500MB를 넘습니다")
            # In a thread, because a slow disk would stop every other request meanwhile.
            await asyncio.to_thread(file.write, chunk)


async def inspect(path: Path, kind: AssetKind) -> MediaInfo:
    """Ask ffprobe, because the type the browser sent is only a guess from the file's name."""
    stream_type = "audio" if kind == "audio" else "video"
    command = [
        *("ffprobe", "-v", "error", "-of", "json"),
        *("-select_streams", f"{stream_type[0]}:0", "-show_streams", "-show_format"),
        # Only the first frame says how a photo from a phone is turned.
        *("-show_frames", "-read_intervals", "%+#1"),
        str(path),
    ]
    result = await run_process(command, timeout=30)
    if result.exit_code != 0:
        raise BadFile("읽을 수 없는 파일입니다")
    found = json.loads(result.stdout)

    if found["format"]["format_name"] not in FORMATS[kind]:
        raise BadFile("파일의 내용이 확장자와 다릅니다")
    if not found.get("streams"):
        raise BadFile("파일 안에 재생할 내용이 없습니다")
    [stream] = found["streams"]
    duration = found["format"].get("duration")
    if kind != "image" and duration is None:
        raise BadFile("길이를 알 수 없는 파일입니다")
    width, height = stream.get("width"), stream.get("height")
    if is_on_its_side(found.get("frames", [])):
        width, height = height, width
    return MediaInfo(width, height, None if kind == "image" else float(duration))


def is_on_its_side(frames: list[dict[str, Any]]) -> bool:
    """Phones store an upright picture lying down, with a note that says how to turn it."""
    notes = [note for frame in frames for note in frame.get("side_data_list", [])]
    return any(note.get("rotation", 0) % 180 == 90 for note in notes)
