"""What the assistant can do, offered over MCP because that is how the CLI accepts tools."""

import tempfile
import uuid
from pathlib import Path
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Context, Image
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from app.making.assistant import drafts
from app.making.assistant.drafts import Draft
from app.making.video.commands import Command, CommandError, apply
from app.making.video.document import VideoDocument
from app.making.video.rendering.renderer import render_frames

server = MCPServer("video")


@server.tool()
async def read_layers(
    context: Context, layer_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=50)]
) -> list[dict[str, Any]]:
    """Read every field of some layers. Read a layer before changing it."""
    draft = current_draft(context)
    found = [layer for layer in draft.document.layers if layer.id in layer_ids]
    if len(found) < len(set(layer_ids)):
        raise ToolError("some of these layers don't exist")
    return [layer.model_dump(mode="json") for layer in found]


@server.tool()
async def edit_video(
    context: Context, commands: Annotated[list[Command], Field(min_length=1, max_length=100)]
) -> str:
    """Change the video. The commands run in order, and if one is wrong none of them count.

    Positions and sizes are pixels from the top left. Times are frames.
    """
    draft = current_draft(context)
    before = draft.document
    try:
        draft.document = apply(before, commands)
    except CommandError as error:
        raise ToolError(f"nothing was changed: {error}") from error
    return describe_changes(before, draft.document)


@server.tool()
async def preview_frames(
    context: Context, frames: Annotated[list[int], Field(min_length=1, max_length=4)]
) -> list[Image]:
    """See how the video looks at some frames, with your changes. It takes a few seconds."""
    document = current_draft(context).document
    last = document.duration - 1
    if any(frame < 0 or frame > last for frame in frames):
        raise ToolError(f"the frames go from 0 to {last}")
    with tempfile.TemporaryDirectory() as folder:
        pictures = await render_frames(document, list(dict.fromkeys(frames)), Path(folder))
        return [Image(data=picture.read_bytes(), format="png") for picture in pictures]


def describe_changes(before: VideoDocument, after: VideoDocument) -> str:
    """Say which layers are different now, also the linked ones that no command named."""
    old = {layer.id: layer for layer in before.layers}
    new = {layer.id: layer for layer in after.layers}
    groups = {
        "changed": [layer.name for id, layer in new.items() if id in old and layer != old[id]],
        "added": [f"{layer.name} ({id})" for id, layer in new.items() if id not in old],
        "removed": [layer.name for id, layer in old.items() if id not in new],
    }
    lines = [f"{verb} {len(names)}: {', '.join(names)}" for verb, names in groups.items() if names]
    if [id for id in old if id in new] != [id for id in new if id in old]:
        lines.append("the layers are stacked in another order")
    return "\n".join(["done", *lines])


def current_draft(context: Context) -> Draft:
    """Find the draft this call is about, from the token that came with it."""
    request = context.request_context.request
    header = request.headers.get("authorization", "") if request else ""
    draft = drafts.find_draft(header.removeprefix("Bearer "))
    if draft is None:
        raise ToolError("this request is over")
    draft.tool_calls += 1
    if draft.tool_calls > drafts.MAX_TOOL_CALLS:
        raise ToolError("too many tool calls. Stop here and tell the user what is left")
    return draft


def outline(document: VideoDocument) -> list[dict[str, Any]]:
    """Enough to know which layer is which. `read_layers` has the rest."""
    fields = {"id", "element_id", "kind", "name", "start", "duration", "text"}
    return [layer.model_dump(mode="json", include=fields) for layer in document.layers]
