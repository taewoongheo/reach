"""Making the voice and the pictures, against services that only pretend."""

import asyncio
import base64
import json
import subprocess
import uuid

import httpx
import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import select

from app.assets import files
from app.config import settings
from app.pipeline import steps
from app.pipeline.steps import StepContext
from app.planning.template import build_plan
from app.production import muse, narration, provider, scenes, speech, word_times
from app.production.background import remove_background
from app.production.provider import ProviderError
from app.production.scenes import SceneError, make_scenes
from app.production.shots import EpisodeDraft, write_shots
from app.production.word_times import HeardWord, ListeningError, match
from app.tables import AssetRow, ContentRow, GenerationRow, RunRow
from app.video import store
from tests.fakes import ScriptedModel, client
from tests.planning_samples import DEADLIFT
from tests.production_samples import EPISODE, SLOTS

PLAN = build_plan("deadlift", DEADLIFT)
VIDEOS = {"hook", "day3_motion", "day6_learning"}


@pytest.fixture(scope="session")
def drawings(tmp_path_factory) -> dict[str, bytes]:
    """A white square on magenta, as a picture and as a video of four seconds."""
    folder = tmp_path_factory.mktemp("drawings")
    character = "drawbox=x=60:y=40:w=40:h=80:color=white:t=fill"
    source = ["-f", "lavfi", "-i", f"color=0xFF00FF:s=160x160:r=24:d=4,{character}"]
    ffmpeg = ["ffmpeg", "-v", "error", *source]
    subprocess.run([*ffmpeg, "-frames:v", "1", folder / "image.png"], check=True)
    subprocess.run([*ffmpeg, "-pix_fmt", "yuv420p", folder / "video.mp4"], check=True)
    return {
        "image": (folder / "image.png").read_bytes(),
        "video": (folder / "video.mp4").read_bytes(),
    }


class PretendMuse:
    """Answers like the service, and remembers the orders by the action they ask for."""

    def __init__(self, drawings: dict[str, bytes]) -> None:
        self.drawings = drawings
        self.images: list[dict] = []
        self.videos: list[dict] = []
        self.refused: set[str] = set()
        self.failed_videos: set[str] = set()
        self.stuck = False

    def answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/v1/")
        if request.method == "POST":
            order = json.loads(request.content)
            if any(f"The {slot} pose." in order["prompt"] for slot in self.refused):
                error = {"message": "not allowed", "code": "content_policy_violation"}
                return httpx.Response(400, json={"error": error})
            if path == "images/edits":
                self.images.append(order)
                picture = base64.b64encode(self.drawings["image"]).decode()
                return httpx.Response(200, json={"data": [{"b64_json": picture}]})
            self.videos.append(order)
            return httpx.Response(200, json={"id": f"video-{len(self.videos)}", "status": "queued"})
        if path.endswith("/content"):
            return httpx.Response(200, content=self.drawings["video"])
        order_id = path.split("/")[1]
        if self.stuck:
            return httpx.Response(200, json={"id": order_id, "status": "in_progress"})
        if order_id in self.failed_videos:
            error = {"message": "too busy", "retryable": True}
            return httpx.Response(200, json={"id": order_id, "status": "failed", "error": error})
        return httpx.Response(200, json={"id": order_id, "status": "completed"})


def pretend_client(answer) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url="https://service.test/v1/", transport=httpx.MockTransport(answer)
    )


@pytest.fixture
def service(drawings, monkeypatch, tmp_path) -> PretendMuse:
    pretend = PretendMuse(drawings)
    monkeypatch.setattr(muse, "open_client", lambda: pretend_client(pretend.answer))
    for name in (*scenes.CHARACTER, *scenes.LIT_MUSCLES):
        path = settings.character_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(drawings["image"])
    return pretend


@pytest.fixture
async def order(session):
    """Everything `make_scenes` needs for one run."""
    content = ContentRow(id=uuid.uuid4(), exercise="deadlift")
    run = RunRow(id=uuid.uuid4(), content_id=content.id)
    session.add(content)
    await session.flush()
    session.add(run)
    await session.commit()
    voice = narration.estimate(narration.write_script(PLAN))
    shots = await write_shots(client(ScriptedModel(EPISODE.model_dump())), PLAN, voice)
    return run.id, shots, {slot: voice.seconds_of(slot) for slot in shots}


async def load_scenes(session) -> dict[str, GenerationRow]:
    await session.rollback()  # a new look, and not the one from before
    rows = await session.scalars(select(GenerationRow).execution_options(populate_existing=True))
    return {row.slot: row for row in rows}


# The pictures


async def test_every_scene_is_made_once(service, order, session):
    made = await make_scenes(*order)
    assert set(made) == set(SLOTS)
    assert (len(service.images), len(service.videos)) == (6, 3)
    assert all(files.path_of(asset_id).exists() for asset_id in made.values())

    assert await make_scenes(*order) == made
    assert (len(service.images), len(service.videos)) == (6, 3)

    rows = await load_scenes(session)
    assert {row.status for row in rows.values()} == {"succeeded"}
    # Four seconds is the shortest video the service makes.
    cost = sum(row.cost_usd for row in rows.values())
    seconds = sum(video["duration"] for video in service.videos)
    assert cost == pytest.approx(6 * muse.IMAGE_USD + seconds * muse.VIDEO_USD_PER_SECOND)


async def test_lit_muscles_are_copied_from_the_first_lit_picture(service, order):
    await make_scenes(*order)
    [guide] = [o for o in service.images if "The day10_payoff pose." in o["prompt"]]
    [close_up] = [o for o in service.images if "The day6_muscle pose." in o["prompt"]]
    [problem] = [o for o in service.images if "The day1_problem pose." in o["prompt"]]
    assert [len(o["images"]) for o in (problem, guide, close_up)] == [2, 4, 5]
    for picture in (*service.images, *service.videos):
        sent = picture.get("images") or picture["reference_images"]
        # The service refuses a prompt that names a picture that was not sent.
        assert f"@Image{len(sent)}" in picture["prompt"]
        assert f"@Image{len(sent) + 1}" not in picture["prompt"]


async def test_a_refused_scene_does_not_waste_the_others(service, order, session):
    service.refused = {"day1_cue"}
    with pytest.raises(SceneError, match="day1_cue: .*not allowed"):
        await make_scenes(*order)
    rows = await load_scenes(session)
    assert rows["day1_cue"].status == "failed"
    assert [row.status for row in rows.values()].count("succeeded") == 8

    service.refused = set()
    images = len(service.images)
    assert set(await make_scenes(*order)) == set(SLOTS)
    assert len(service.images) == images + 1


async def test_a_video_that_was_ordered_is_collected_and_not_ordered_again(service, order, session):
    service.stuck = True
    working = asyncio.create_task(make_scenes(*order))
    async with asyncio.timeout(10):
        while sum(row.order_id is not None for row in (await load_scenes(session)).values()) < 3:
            await asyncio.sleep(0.05)
    working.cancel()
    with pytest.raises(asyncio.CancelledError):
        await working
    await scenes.abandon(order[0])
    assert (await load_scenes(session))["hook"].status == "cancelled"

    service.stuck = False
    assert set(await make_scenes(*order)) == set(SLOTS)
    assert len(service.videos) == 3


async def test_a_video_that_failed_is_ordered_again(service, order):
    service.failed_videos = {"video-1"}
    with pytest.raises(SceneError, match="too busy"):
        await make_scenes(*order)
    await make_scenes(*order)
    assert len(service.videos) == 4


async def test_a_picture_that_cannot_be_read_leaves_no_file(service, order, session):
    service.drawings = {**service.drawings, "image": b"not a picture"}
    before = set(settings.data_dir.glob("assets/*"))
    with pytest.raises(SceneError):
        await make_scenes(*order)
    # The videos are fine and stay: the one that came, and its cut-out.
    new = {path.name for path in set(settings.data_dir.glob("assets/*")) - before}
    assert new == {str(id) for id in await session.scalars(select(AssetRow.id))}


async def test_runs_can_need_the_same_closing_scene_at_once(
    session, drawings, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    settings.cta_dir.mkdir(parents=True)
    (settings.cta_dir / "start.png").write_bytes(drawings["image"])
    first, *others = await asyncio.gather(*(scenes.closing_scenes() for _ in range(4)))
    assert first["cta_start"] is not None
    assert all(other == first for other in others)


async def test_an_approved_plan_becomes_an_edit_with_pictures_and_voice(
    service, voice_service, session, monkeypatch
):
    """The steps after the approval, as the pipeline runs them."""

    async def hear(audio, words) -> list[float]:
        return [index / 3 for index in range(len(words))]

    monkeypatch.setattr(word_times, "find_word_times", hear)
    monkeypatch.setattr(word_times, "check_ready", lambda: None)
    monkeypatch.setattr(settings, "muse_api_key", SecretStr("test"))
    content = ContentRow(id=uuid.uuid4(), exercise="deadlift")
    run = RunRow(id=uuid.uuid4(), content_id=content.id)
    session.add(content)
    await session.flush()
    session.add(run)
    await session.commit()

    context = StepContext(run.id, None, client(ScriptedModel(EPISODE.model_dump())))
    state = {"plan": PLAN.model_dump()}
    for step in (steps.make_voice, steps.write_shots, steps.make_assets, steps.assemble_video):
        # The state is saved as JSON between two steps.
        state |= json.loads(json.dumps(await step(state, context)))

    video = await store.load(session, uuid.UUID(state["video_id"]))
    kinds = [layer.kind for layer in video.document.layers]
    assert (kinds.count("image"), kinds.count("video"), kinds.count("audio")) == (6, 3, 1)


async def test_missing_references_are_noticed_before_anything_is_ordered(service, order):
    (settings.character_dir / "face.png").unlink()
    with pytest.raises(SceneError, match="face.png"):
        await make_scenes(*order)
    assert service.images == service.videos == []


async def test_the_background_becomes_transparent(drawings, tmp_path):
    source, output = tmp_path / "source", tmp_path / "output"
    source.write_bytes(drawings["image"])
    await remove_background(source, "image", output)
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", output, "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
        capture_output=True,
        check=True,
    ).stdout
    corner, middle = raw[:4], raw[(80 * 160 + 80) * 4 :][:4]
    assert corner[3] == 0
    assert middle == b"\xff\xff\xff\xff"


# The prompts


async def test_each_prompt_has_the_same_fixed_parts(order):
    _, shots, seconds = order
    assert set(shots) == set(SLOTS)
    for slot, shot in shots.items():
        # A close-up shows only muscles.
        assert (EPISODE.equipment in shot.prompt) == (slot != "day6_muscle")
        assert "#FF00FF" in shot.prompt
        assert ("lit in orange" in shot.prompt) == slot.startswith(("day6", "day10"))
        assert (f"complete after {seconds[slot]:.1f} seconds" in shot.prompt) == (slot in VIDEOS)


@pytest.mark.parametrize(
    ("slot", "muscles"),
    [("day1_cue", "the hamstrings"), ("day6_muscle", ""), ("day10_payoff", "the glutes")],
)
def test_muscles_are_lit_only_where_the_format_allows_it(slot, muscles):
    draft = EPISODE.model_dump()
    draft[slot]["lit_muscles"] = muscles
    with pytest.raises(ValidationError, match=slot):
        EpisodeDraft.model_validate(draft)


# The voice


def test_a_scene_lasts_until_the_next_line_begins():
    lines = narration.write_script(PLAN)
    assert [line.text for line in lines if line.is_card] == [
        *("Day one.", "Day three.", "Day six.", "Day ten.")
    ]
    voice = narration.estimate(lines)
    # "What happens after 10 deadlift days?" is six words, and then the card "Day one." begins.
    assert voice.seconds_of("hook") == pytest.approx(6 / narration.WORDS_PER_SECOND)
    last = len(PLAN.scene("cta_start").line.split()) - 1
    assert voice.seconds_of("cta_start") == pytest.approx(
        last / narration.WORDS_PER_SECOND + narration.SECONDS_AFTER_LAST_WORD
    )


def test_misheard_words_get_a_time_between_their_neighbours():
    heard = [HeardWord("Your", 1), HeardWord("10", 2), HeardWord("lads", 3), HeardWord("work", 4)]
    assert match(["your", "ten", "lats", "work."], heard) == [1, 2, 3, 4]
    assert match(["your", "ten", "big", "lats", "work"], heard) == [
        *(1, 2, pytest.approx(2.667, abs=0.01), pytest.approx(3.333, abs=0.01), 4)
    ]
    with pytest.raises(ListeningError):
        match("this is another script".split(), heard)


@pytest.fixture
def voice_service(monkeypatch):
    """Answers with a second of silence, and remembers what it was asked."""
    asked = []
    header = b"RIFF" + (36 + 48000).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little")
    layout = b"\x01\x00\x01\x00" + (24000).to_bytes(4, "little") + (48000).to_bytes(4, "little")
    silence = header + layout + b"\x02\x00\x10\x00data" + (48000).to_bytes(4, "little")
    silence += bytes(48000)

    def answer(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            voices = [{"id": "voices/z1", "display_name": "Zeno"}]
            return httpx.Response(200, json={"voices": voices})
        asked.append(json.loads(request.content))
        sound = {"type": "audio", "data": base64.b64encode(silence).decode()}
        steps = [{"type": "thought"}, {"type": "model_output", "content": [sound]}]
        return httpx.Response(200, json={"steps": steps})

    monkeypatch.setattr(speech, "open_client", lambda: pretend_client(answer))
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("test"))
    return asked


async def test_the_script_is_read_by_the_chosen_voice(voice_service, session, monkeypatch):
    async def hear(audio, words) -> list[float]:
        return [index / 10 for index in range(len(words))]

    monkeypatch.setattr(word_times, "find_word_times", hear)
    monkeypatch.setattr(word_times, "check_ready", lambda: None)
    voice = await narration.record(uuid.uuid4(), PLAN)

    [asked] = voice_service
    assert asked["generation_config"]["speech_config"] == [{"voice": "voices/z1"}]
    [content] = asked["input"][0]["content"]
    assert content["text"].splitlines()[:3] == [
        "What happens after 10 deadlift days?",
        "Day one.",
        PLAN.scene("day1_problem").line,
    ]
    assert files.path_of(voice.asset_id).exists()
    assert voice.lines[1].word_starts == [0.6, 0.7]


async def test_nothing_is_read_aloud_that_could_not_be_timed(voice_service, monkeypatch):
    monkeypatch.setattr(settings, "whisper_model", None)
    with pytest.raises(ListeningError, match="WHISPER_MODEL"):
        await narration.record(uuid.uuid4(), PLAN)
    assert voice_service == []


async def test_a_voice_that_was_paid_for_is_used_again(voice_service, session, monkeypatch):
    async def hear_nothing(audio, words) -> list[float]:
        raise ListeningError("nothing was heard")

    monkeypatch.setattr(word_times, "find_word_times", hear_nothing)
    monkeypatch.setattr(word_times, "check_ready", lambda: None)
    run_id = uuid.uuid4()
    for _ in range(2):
        with pytest.raises(ListeningError):
            await narration.record(run_id, PLAN)
    assert len(voice_service) == 1


# The calls


@pytest.fixture
def no_waiting(monkeypatch) -> list:
    asked_waits = []

    def wait_seconds(attempt, first_wait, asked) -> float:
        asked_waits.append(asked)
        return 0

    monkeypatch.setattr(provider, "wait_seconds", wait_seconds)
    return asked_waits


def in_order(*answers):
    """Give the listed answers, and raise the ones that are errors."""
    left = list(answers)

    def answer(request: httpx.Request) -> httpx.Response:
        given = left.pop(0)
        if isinstance(given, Exception):
            raise given
        return given

    answer.left = left
    return answer


BUSY = httpx.Response(429, headers={"retry-after": "7"}, json={"error": {"message": "slow down"}})


async def test_a_busy_service_is_asked_again(no_waiting):
    answer = in_order(BUSY, httpx.ConnectError("no route"), httpx.Response(200))
    response = await provider.call(pretend_client(answer), "POST", "videos")
    assert response.status_code == 200
    assert no_waiting == ["7", None]


async def test_giving_up_says_what_the_service_said(no_waiting):
    answer = in_order(*[BUSY] * provider.MAX_ATTEMPTS)
    with pytest.raises(ProviderError, match="429: slow down"):
        await provider.call(pretend_client(answer), "POST", "videos")


@pytest.mark.parametrize(("method", "tried_again"), [("GET", True), ("POST", False)])
async def test_an_order_is_not_repeated_when_its_answer_got_lost(no_waiting, method, tried_again):
    answer = in_order(httpx.ReadTimeout("late"), httpx.Response(200))
    if tried_again:
        await provider.call(pretend_client(answer), method, "videos/1")
    else:
        with pytest.raises(ProviderError, match="ReadTimeout"):
            await provider.call(pretend_client(answer), method, "videos")
    assert len(answer.left) == (0 if tried_again else 1)


def test_waiting_gets_longer_but_follows_the_service():
    assert provider.wait_seconds(1, 2, "7") == 7
    assert provider.wait_seconds(1, 2, "9999") == provider.MAX_WAIT_SECONDS
    assert 2 <= provider.wait_seconds(1, 2, None) <= 3
    assert 8 <= provider.wait_seconds(3, 2, None) <= 12
