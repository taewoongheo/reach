import asyncio
import json
import subprocess
import uuid

import pytest
from pydantic import ValidationError

from app.planning.template import build_plan
from app.tables import AssetRow
from app.video import renders, store
from app.video.assemble import FPS, assemble
from app.video.document import ImageLayer, ShapeLayer, TextLayer, VideoDocument, VideoLayer
from app.video.renderer import RenderError, render_frames, render_mp4
from tests.planning_samples import DEADLIFT
from tests.video_samples import document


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


async def test_a_layer_can_only_show_a_file_that_was_uploaded(client, session, video):
    sound = AssetRow(id=uuid.uuid4(), name="a.mp3", kind="audio", content_type="audio/mpeg")
    session.add(sound)
    await session.commit()
    layer = {"name": "a", "duration": 1, "width": 9, "height": 9}

    async def save_picture(asset_id) -> int:
        picture = ImageLayer(asset_id=asset_id, **layer)
        body = VideoDocument(layers=[picture]).model_dump(mode="json")
        path = f"/videos/{video['id']}"
        return (await client.put(path, json={"version": 1, "document": body})).status_code

    assert await save_picture(uuid.uuid4()) == 422
    assert await save_picture(sound.id) == 422
    sound.kind = "image"
    await session.commit()
    assert await save_picture(sound.id) == 200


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


async def test_clicking_three_times_makes_one_mp4(client, video):
    path = f"/videos/{video['id']}/renders"
    answers = await asyncio.gather(*(client.post(path) for _ in range(3)))
    assert len({answer.json()["id"] for answer in answers}) == 1

    changed = (await save(client, video, "two")).json()
    assert (await client.post(path)).json()["version"] == changed["version"]
    assert len((await client.get(path)).json()) == 2


@pytest.mark.parametrize("waiting", [True, False])
@pytest.mark.parametrize("if_stopped", ["cancelled", "queued"])
async def test_a_stopped_render_says_so(client, video, monkeypatch, waiting, if_stopped):
    started = asyncio.Event()

    async def never_ends(*args) -> None:
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(renders, "render_mp4", never_ends)
    render = (await client.post(f"/videos/{video['id']}/renders")).json()
    if waiting:
        await renders.one_at_a_time.acquire()
    work = asyncio.create_task(renders.perform(uuid.UUID(render["id"]), if_stopped=if_stopped))
    try:
        if waiting:
            await asyncio.sleep(0)
        else:
            await started.wait()
        work.cancel()
        with pytest.raises(asyncio.CancelledError):
            await work
    finally:
        if waiting:
            renders.one_at_a_time.release()

    [render] = (await client.get(f"/videos/{video['id']}/renders")).json()
    assert render["status"] == if_stopped
    assert (render["finished_at"] is None) == (if_stopped == "queued")
