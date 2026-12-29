"""Uploaded files: where they are kept and what is inside them."""

import asyncio
import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import UploadFile

from app.config import settings
from app.process import run_process
from app.tables import AssetKind

MAX_BYTES = 500 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024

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


async def store(upload: UploadFile, asset_id: uuid.UUID) -> tuple[AssetKind, MediaInfo]:
    """Save an upload and look inside it. Nothing stays on disk when the file is refused."""
    kind = KINDS.get(upload.content_type or "")
    if kind is None:
        raise BadFile("PNG, JPEG, WebP, MP4, WebM, MP3, M4A, WAV 파일만 올릴 수 있습니다")
    path = path_of(asset_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        await _write(upload, path)
        return kind, await inspect(path, kind)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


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
