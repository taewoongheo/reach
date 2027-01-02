import asyncio
import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.engine.llm.claude_cli import ClaudeCLI, EventStream
from app.engine.llm.client import get_llm
from app.engine.llm.model import FinishedWork, LLMError, TextWritten, ToolServer, ToolUsed, Usage
from app.main import app
from app.making.assistant import drafts
from app.making.assistant.service import AssistantRequest, answer
from app.making.assistant.tools import describe_changes
from app.making.video import store
from app.making.video.commands import (
    CommandError,
    CopyLayer,
    RemoveLayers,
    ShiftLayers,
    UpdateLayers,
    apply,
)
from app.making.video.document import TextLayer, VideoDocument
from app.tables import LLMCallRow
from tests import fakes
from tests.video_samples import texts


async def call_tool(token: str, name: str, arguments: dict) -> dict:
    """Call a tool the way the CLI does: over HTTP, with the token of its request."""
    call = {"name": name, "arguments": arguments}
    headers = {
        "authorization": f"Bearer {token}",
        "accept": "application/json, text/event-stream",
    }
    async with AsyncClient(transport=ASGITransport(app), base_url=settings.api_url) as client:
        response = await client.post(
            "/mcp/",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": call},
            headers=headers,
        )
    return response.json()["result"]


class ToolUser:
    """Calls the listed tools, then says it is done or raises the given error."""

    def __init__(self, *calls: tuple[str, dict], error: Exception | None = None) -> None:
        self.calls = calls
        self.error = error
        self.results: list[dict] = []
        self.token = ""
        self.prompt = ""

    async def work(self, *, tools: ToolServer, on_event, **request) -> FinishedWork:
        self.token, self.prompt = tools.token, request["prompt"]
        for name, arguments in self.calls:
            on_event(ToolUsed(name=name))
            self.results.append(await call_tool(tools.token, name, arguments))
        if self.error:
            raise self.error
        on_event(TextWritten(text="done"))
        return FinishedWork(text="done", usage=Usage(output_tokens=5))


@pytest.fixture
def use_model():
    def use(model) -> None:
        app.dependency_overrides[get_llm] = lambda: fakes.client(model)

    yield use
    app.dependency_overrides.clear()


async def ask(client, video: dict, **changes):
    body = {"version": video["version"], "message": "make it bigger"} | changes
    return await client.post(f"/videos/{video['id']}/assistant", json=body)


def events_of(response) -> list[dict]:
    lines = response.text.splitlines()
    return [json.loads(line.removeprefix("data: ")) for line in lines if line.startswith("data: ")]


def update(video: dict, **changes) -> tuple[str, dict]:
    ids = [layer["id"] for layer in video["document"]["layers"]]
    command = {"type": "update_layers", "layer_ids": ids, "changes": changes}
    return "edit_video", {"commands": [command]}


async def test_everything_one_request_changes_is_one_step_to_undo(
    client, session, started_app, video, use_model
):
    use_model(ToolUser(update(video, font_size=90), update(video, color="#FF0000")))
    events = events_of(await ask(client, video))
    assert [event["type"] for event in events] == ["tool", "tool", "text", "finished"]
    assert events[-1]["changed"] is True

    edited = (await client.get(f"/videos/{video['id']}")).json()
    [layer] = edited["document"]["layers"]
    assert (layer["font_size"], layer["color"]) == (90, "#FF0000")

    body = {"version": edited["version"]}
    undone = (await client.post(f"/videos/{video['id']}/undo", json=body)).json()
    assert undone["document"] == video["document"]
    call = await session.scalar(select(LLMCallRow))
    assert (call.purpose, call.output_tokens) == ("edit_video", 5)


async def test_a_request_that_fails_changes_nothing(client, session, started_app, video, use_model):
    use_model(ToolUser(update(video, font_size=90), error=LLMError("overloaded", retryable=True)))
    events = events_of(await ask(client, video))
    assert events[-1] == {"type": "failed", "message": "overloaded"}
    assert (await client.get(f"/videos/{video['id']}")).json() == video


async def test_stopping_a_request_stops_the_model_and_changes_nothing(client, session, video):
    class Stuck:
        cancelled = False

        async def work(self, *, tools, on_event, **request):
            draft = drafts.find_draft(tools.token)
            assert draft
            draft.document = VideoDocument()
            on_event(TextWritten(text="working"))
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.cancelled = True
                raise

    model = Stuck()
    async with SessionLocal() as own_session:
        loaded = await store.load(own_session, uuid.UUID(video["id"]))
    request = AssistantRequest(version=loaded.version, message="hi")
    stream = answer(fakes.client(model), loaded, request)
    assert await anext(stream) == TextWritten(text="working")
    await stream.aclose()

    assert model.cancelled
    assert (await client.get(f"/videos/{video['id']}")).json() == video


async def test_a_request_about_an_old_version_is_refused(client, session, video, use_model):
    use_model(ToolUser())
    assert (await ask(client, video, version=video["version"] + 1)).status_code == 409


async def test_a_token_works_only_during_its_own_request(
    client, session, started_app, video, use_model
):
    model = ToolUser()
    use_model(model)
    await ask(client, video)
    for token in (model.token, "guess", ""):
        result = await call_tool(token, *update(video, font_size=90))
        assert result["isError"] is True


async def test_the_model_reads_why_a_tool_refused(
    client, session, started_app, video, use_model, monkeypatch
):
    monkeypatch.setattr(drafts, "MAX_TOOL_CALLS", 2)
    model = ToolUser(
        update(video, font_sise=90), ("preview_frames", {"frames": [999]}), update(video, x=1)
    )
    use_model(model)
    assert events_of(await ask(client, video))[-1]["changed"] is False
    reasons = [result["content"][0]["text"] for result in model.results]
    assert "font_sise" in reasons[0]
    assert "from 0 to 29" in reasons[1]
    assert "too many tool calls" in reasons[2]


def captions(*names: str) -> VideoDocument:
    return VideoDocument(
        layers=[
            TextLayer(name=name, start=30 * index, duration=30, width=100, height=50, text=name)
            for index, name in enumerate(names)
        ]
    )


def test_commands_touch_only_the_layers_they_name():
    before = captions("one", "two", "three")
    untouched = before.model_copy(deep=True)
    one, two, three = (layer.id for layer in before.layers)
    after = apply(
        before,
        [
            UpdateLayers(type="update_layers", layer_ids=[one], changes={"font_size": 90}),
            RemoveLayers(type="remove_layers", layer_ids=[two]),
            ShiftLayers(type="shift_layers", layer_ids=[three], frames=-30),
        ],
    )
    assert [(layer.name, layer.start) for layer in after.layers] == [("one", 0), ("three", 30)]
    assert after.layers[0] == before.layers[0].model_copy(update={"font_size": 90})
    assert before == untouched


def test_a_new_look_goes_to_all_copies_but_a_new_text_does_not():
    before = captions("one", "two", "three")
    one, two, three = (layer.id for layer in before.layers)
    linked = apply(before, [CopyLayer(type="copy_layer", layer_id=one, changes={"start": 200})])
    [original, *_], [*_, copy] = texts(before.layers), texts(linked.layers)
    assert (copy.start, copy.text) == (200, original.text)

    look = {"color": "#FF0000", "font_size": 90, "text": "new"}
    changed = apply(linked, [UpdateLayers(type="update_layers", layer_ids=[one], changes=look)])
    colors = {layer.id: (layer.color, layer.font_size) for layer in texts(changed.layers)}
    assert colors[one] == colors[copy.id] == ("#FF0000", 90)
    assert colors[two] == colors[three] != colors[one]
    assert texts(changed.layers)[-1].text == original.text


def test_a_copy_can_be_changed_on_its_own():
    before = captions("one", "two")
    one = before.layers[0].id
    linked = apply(before, [CopyLayer(type="copy_layer", layer_id=one)])
    copy = linked.layers[-1].id

    def paint(document: VideoDocument, color: str, only_these: bool = False) -> VideoDocument:
        command = UpdateLayers(
            type="update_layers",
            layer_ids=[copy],
            changes={"color": color},
            only_these=only_these,
        )
        return apply(document, [command])

    def colors(document: VideoDocument) -> list[str]:
        return [layer.color for layer in texts(document.layers)]

    alone = paint(linked, "#FF0000", only_these=True)
    assert colors(alone) == [*colors(before), "#FF0000"]
    # From now on they have nothing to do with each other.
    assert colors(paint(alone, "#00FF00")) == [*colors(before), "#00FF00"]


def test_the_model_learns_what_changed_besides_the_layer_it_named():
    before = captions("one", "two")
    one = before.layers[0].id
    linked = apply(before, [CopyLayer(type="copy_layer", layer_id=one, changes={"name": "copy"})])
    red = UpdateLayers(type="update_layers", layer_ids=[one], changes={"color": "#FF0000"})
    after = apply(
        linked, [red, RemoveLayers(type="remove_layers", layer_ids=[before.layers[1].id])]
    )
    assert describe_changes(linked, after) == "done\nchanged 2: one, copy\nremoved 1: two"

    upside_down = before.model_copy(update={"layers": before.layers[::-1]})
    assert "another order" in describe_changes(before, upside_down)


async def test_the_model_is_told_which_layers_the_user_pointed_at(client, video, use_model):
    model = ToolUser()
    use_model(model)
    layer = video["document"]["layers"][0]
    await ask(client, video, layer_ids=[layer["id"]])
    assert f"- {layer['name']} ({layer['id']})" in model.prompt


@pytest.mark.parametrize("changes", [{"font_size": 9000}, {"kind": "shape"}, {"start": -1}])
def test_a_wrong_command_undoes_the_ones_before_it(changes):
    before = captions("one", "two")
    good = RemoveLayers(type="remove_layers", layer_ids=[before.layers[0].id])
    bad = UpdateLayers(type="update_layers", layer_ids=[before.layers[1].id], changes=changes)
    with pytest.raises(CommandError, match="command 2"):
        apply(before, [good, bad])
    assert len(before.layers) == 2


def test_the_stream_of_the_cli_becomes_events():
    def piece(event: dict) -> dict:
        return {"type": "stream_event", "event": event}

    def text(value: str) -> list[dict]:
        start = {"type": "content_block_start", "content_block": {"type": "text"}}
        delta = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": value}}
        return [piece(start), piece(delta)]

    tool = {"type": "tool_use", "name": "mcp__video__edit_video", "input": {}}
    result = {"type": "result", "result": "ab"}
    events = []
    stream = EventStream(events.append)
    lines = [*text("a"), {"type": "assistant", "message": {"content": [tool]}}, *text("b"), result]
    for line in lines:
        stream.read_line(json.dumps(line))

    assert events == [
        TextWritten(text="a"),
        ToolUsed(name="edit_video"),
        TextWritten(text="\n\n"),
        TextWritten(text="b"),
    ]
    assert json.loads(stream.result) == result


async def test_the_cli_gets_the_token_in_a_file_and_no_other_tools(tmp_path):
    # A stand-in for the claude command that reports how it was started.
    command = tmp_path / "claude"
    command.write_text(
        """#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
config = json.load(open(args[args.index("--mcp-config") + 1]))
print(json.dumps({"type": "result", "result": json.dumps({"args": args, "config": config})}))
"""
    )
    command.chmod(0o755)
    finished = await ClaudeCLI(str(command)).work(
        model="sonnet",
        system="s",
        prompt="p",
        tools=ToolServer("video", "http://localhost/mcp/", "secret-token"),
        on_event=lambda event: None,
    )
    seen = json.loads(finished.text)
    server = seen["config"]["mcpServers"]["video"]
    assert server["headers"]["Authorization"] == "Bearer secret-token"
    assert "secret-token" not in " ".join(seen["args"])
    assert seen["args"][seen["args"].index("--tools") + 1] == ""
