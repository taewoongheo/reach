"""Calls the Node program that draws a document with the same React code as the editor."""

import json
import tempfile
from collections.abc import Callable
from pathlib import Path

from app.config import WEB, settings
from app.process import run_process
from app.video.document import VideoDocument

TIMEOUT_SECONDS = 15 * 60


class RenderError(Exception):
    pass


async def render_mp4(
    document: VideoDocument, output: Path, on_progress: Callable[[float], None]
) -> None:
    # Written under another name first, so a half-finished file is never taken for a result.
    unfinished = output.with_name(f"unfinished-{output.name}")
    try:
        await _run({"document": document, "video": unfinished}, on_progress)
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
    await _run({"document": document, "stills": stills, "scale": scale}, lambda progress: None)
    return outputs


async def _run(request: dict, on_progress: Callable[[float], None]) -> None:
    def read_line(line: str) -> None:
        # The program prints {"progress": 0.4} lines. Libraries it uses may print other things.
        if line.startswith('{"progress"'):
            on_progress(json.loads(line)["progress"])

    request["assets_url"] = f"{settings.api_url}/assets"
    with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
        json.dump(request, file, default=_to_json)
        file.flush()
        completed = await run_process(
            ["node", "--import", "tsx", "scripts/render.mts", file.name],
            cwd=WEB,
            timeout=TIMEOUT_SECONDS,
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
