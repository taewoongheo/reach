import asyncio
import json
import subprocess
import uuid

import pytest
from pydantic import ValidationError

from app.planning.template import build_plan
from app.tables import ContentRow, RunRow
from app.video import store
from app.video.assemble import FPS, assemble
from app.video.document import ShapeLayer, TextLayer, VideoDocument, VideoLayer
from app.video.renderer import RenderError, render_frames, render_mp4
from tests.planning_samples import DEADLIFT


def document(text: str = "hello") -> VideoDocument:
    layer = TextLayer(name="caption", duration=30, width=100, height=50, text=text)
    return VideoDocument(layers=[layer])


@pytest.fixture
async def video(client, session) -> dict:
    content = ContentRow(id=uuid.uuid4(), exercise="deadlift")
    session.add(content)
    await session.flush()
    run = RunRow(id=uuid.uuid4(), content_id=content.id)
    session.add(run)
    await session.flush()
    video_id = await store.create(session, run.id, document("one"))
    await session.commit()
    return (await client.get(f"/videos/{video_id}")).json()


def text_of(video: dict) -> str:
    return video["document"]["layers"][0]["text"]


async def save(client, video: dict, text: str):
    body = {"version": video["version"], "document": document(text).model_dump(mode="json")}
    return await client.put(f"/videos/{video['id']}", json=body)


async def step(client, video: dict, direction: str) -> dict:
    response = await client.post(
        f"/videos/{video['id']}/{direction}", json={"version": video["version"]}
    )
    return response.json()


async def test_undo_and_redo_walk_through_the_saved_versions(client, video):
    video = (await save(client, video, "two")).json()
    video = (await save(client, video, "three")).json()
    video = await step(client, await step(client, video, "undo"), "undo")
    assert text_of(video) == "one"
    assert (video["can_undo"], video["can_redo"]) == (False, True)
    # The version goes up on every change, so an editor that is behind always notices.
    assert video["version"] == 5

    video = await step(client, video, "redo")
    assert text_of(video) == "two"
    video = (await save(client, video, "four")).json()
    assert video["can_redo"] is False
    assert text_of(await step(client, video, "undo")) == "two"


async def test_of_two_edits_on_the_same_version_one_is_refused(client, video):
    answers = await asyncio.gather(save(client, video, "mine"), save(client, video, "yours"))
    assert sorted(answer.status_code for answer in answers) == [200, 409]


async def test_only_the_last_revisions_are_kept(client, video, monkeypatch):
    monkeypatch.setattr(store, "MAX_REVISIONS", 3)
    for text in ("two", "three", "four"):
        video = (await save(client, video, text)).json()
    for _ in range(5):
        video = await step(client, video, "undo")
    assert text_of(video) == "two"


def test_an_edit_with_a_misspelled_field_is_refused():
    with pytest.raises(ValidationError, match="font_siz"):
        TextLayer(name="a", duration=1, width=1, height=1, text="", font_siz=20)


def test_a_video_layer_cannot_outlast_its_file():
    file = {"asset_id": uuid.uuid4(), "source_frames": 60, "width": 10, "height": 10}
    VideoLayer(name="a", duration=60, **file)
    VideoLayer(name="a", duration=90, loop=True, **file)
    with pytest.raises(ValidationError, match="longer than the rest"):
        VideoLayer(name="a", duration=60, trim_start=10, **file)


def test_the_first_edit_has_every_scene_and_card_without_gaps():
    result = assemble(build_plan("deadlift", DEADLIFT))
    captions = [layer for layer in result.layers if layer.name.endswith(" caption")]
    cards = [layer for layer in result.layers if layer.name.startswith("Day ")]
    assert len(captions) == 11
    assert [layer.text for layer in cards] == ["Day One", "Day Three", "Day Six", "Day Ten"]

    timeline = sorted([*captions, *cards], key=lambda layer: layer.start)
    assert timeline[0].start == 0
    for before, after in zip(timeline, timeline[1:], strict=False):
        assert before.end == after.start
    # The published deadlift episode, with the same lines, is 34.8 seconds long.
    assert 32 < result.duration / FPS < 37


def small_document() -> VideoDocument:
    square = ShapeLayer(name="square", duration=5, width=64, height=64, color="#FF0000")
    return VideoDocument(width=64, height=64, layers=[square])


async def test_the_renderer_makes_an_mp4(tmp_path):
    progress = []
    output = tmp_path / "video.mp4"
    await render_mp4(small_document(), output, progress.append)

    assert progress[-1] == 1
    assert list(tmp_path.iterdir()) == [output]
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", output],
        capture_output=True,
        check=True,
    )
    stream = json.loads(probe.stdout)["streams"][0]
    assert (stream["width"], stream["height"], stream["nb_frames"]) == (64, 64, "5")


async def test_the_renderer_says_why_it_failed(tmp_path):
    with pytest.raises(RenderError, match="99"):
        await render_frames(small_document(), [99], tmp_path)
