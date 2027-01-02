"""Calls the Node program that draws a document with the same React code as the editor."""

import json
import os
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path

from app.common.process import run_process
from app.config import WEB, settings
from app.making.video.document import VideoDocument

VIDEO_TIMEOUT_SECONDS = 15 * 60
FRAMES_TIMEOUT_SECONDS = 60


class RenderError(Exception):
    pass


async def render_mp4(
    document: VideoDocument, output: Path, on_progress: Callable[[float], None]
) -> None:
    # Written under a name of its own first, so a half-finished file is never taken for a result,
    # and a second worker with the same render doesn't write into it.
    unfinished = output.with_name(f"unfinished-{uuid.uuid4()}.mp4")
    try:
        request = {"document": document, "video": unfinished}
        await _run(request, on_progress, VIDEO_TIMEOUT_SECONDS)
        unfinished.replace(output)
    finally:
        unfinished.unlink(missing_ok=True)


async def render_frames(
    document: VideoDocument, frames: list[int], folder: Path, scale: float = 0.5
) -> list[Path]:
    """Draw single frames as PNG files, in the order they were asked for."""
    outputs = [folder / f"{frame}.png" for frame in frames]
    stills = [
        {"frame": frame, "output": output} for frame, output in zip(frames, outputs, strict=True)
    ]
    request = {"document": document, "stills": stills, "scale": scale}
    await _run(request, lambda progress: None, FRAMES_TIMEOUT_SECONDS)
    return outputs


async def _run(request: dict, on_progress: Callable[[float], None], timeout: float) -> None:
    def read_line(line: str) -> None:
        # The program prints {"progress": 0.4} lines. Libraries it uses may print other things.
        if line.startswith('{"progress"'):
            on_progress(json.loads(line)["progress"])

    request["assets_url"] = f"{settings.api_url}/assets"
    with tempfile.TemporaryDirectory() as folder:
        request_file = Path(folder, "request.json")
        request_file.write_text(json.dumps(request, default=_to_json))
        completed = await run_process(
            ["node", "--import", "tsx", "scripts/render.mts", str(request_file)],
            cwd=WEB,
            # The program packs the React code into about 28 MB of temporary files and leaves them.
            # In this folder they go away with it, also when the program is killed.
            env={**os.environ, "TMPDIR": folder},
            timeout=timeout,
            on_line=read_line,
        )
    if completed.exit_code != 0:
        raise RenderError(f"the renderer failed: {completed.stderr.strip()[-1500:]}")


def _to_json(value: object) -> object:
    if isinstance(value, VideoDocument):
        return value.model_dump(mode="json")
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"can't write {type(value)} as JSON")
