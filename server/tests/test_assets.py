import subprocess
import uuid

import pytest

from app.making.assets import files


def make_media(path, *arguments) -> bytes:
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", *arguments, str(path)]
    subprocess.run(command, check=True)
    return path.read_bytes()


async def upload(client, name: str, content: bytes, content_type: str):
    return await client.post("/assets", files={"file": (name, content, content_type)})


@pytest.fixture
def stored_files():
    def names() -> set[str]:
        folder = files.path_of(uuid.uuid4()).parent
        return {path.name for path in folder.glob("*")}

    return names


async def test_an_upload_is_measured_and_served(client, session, tmp_path):
    clip = make_media(tmp_path / "a.mp4", "testsrc=size=64x48:rate=30:duration=1")
    asset = (await upload(client, "clip.mp4", clip, "video/mp4")).json()
    assert (asset["kind"], asset["width"], asset["height"]) == ("video", 64, 48)
    assert asset["duration_seconds"] == pytest.approx(1, abs=0.05)

    served = await client.get(f"/assets/{asset['id']}/file", headers={"range": "bytes=0-3"})
    assert (served.status_code, served.content) == (206, clip[:4])


async def test_a_file_that_is_shown_turned_is_measured_as_shown(client, session, tmp_path):
    make_media(tmp_path / "a.mp4", "testsrc=size=64x48:rate=30:duration=1")
    turn = [
        "ffmpeg",
        "-v",
        "error",
        "-display_rotation",
        "90",
        "-i",
        "a.mp4",
        "-c",
        "copy",
        "b.mp4",
    ]
    subprocess.run(turn, check=True, cwd=tmp_path)
    clip = (tmp_path / "b.mp4").read_bytes()
    asset = (await upload(client, "clip.mp4", clip, "video/mp4")).json()
    assert (asset["width"], asset["height"]) == (48, 64)


@pytest.mark.parametrize(
    ("name", "content", "content_type"),
    [
        ("page.svg", b"<svg onload='alert(1)'/>", "image/svg+xml"),
        ("fake.png", b"not a picture", "image/png"),
    ],
)
async def test_a_refused_file_leaves_nothing_behind(
    client, session, stored_files, name, content, content_type
):
    before = stored_files()
    assert (await upload(client, name, content, content_type)).status_code == 422
    assert stored_files() == before


async def test_a_video_that_is_sent_as_a_picture_is_refused(client, session, tmp_path):
    clip = make_media(tmp_path / "a.mp4", "testsrc=size=64x48:rate=30:duration=1")
    assert (await upload(client, "a.png", clip, "image/png")).status_code == 422


@pytest.mark.parametrize(
    ("name", "content_type", "source"),
    [
        ("a.png", "image/png", "testsrc=size=64x48:duration=0.04"),
        ("a.jpg", "image/jpeg", "testsrc=size=64x48:duration=0.04"),
        ("a.webm", "video/webm", "testsrc=size=64x48:duration=0.2"),
        ("a.mp3", "audio/mpeg", "sine=duration=0.2"),
        ("a.m4a", "audio/mp4", "sine=duration=0.2"),
        ("a.wav", "audio/wav", "sine=duration=0.2"),
    ],
)
async def test_every_kind_of_file_is_accepted(
    client, session, tmp_path, name, content_type, source
):
    content = make_media(tmp_path / name, source)
    assert (await upload(client, name, content, content_type)).status_code == 201


async def test_a_file_that_is_too_big_is_refused(client, session, stored_files, monkeypatch):
    monkeypatch.setattr(files, "MAX_BYTES", 10)
    before = stored_files()
    assert (await upload(client, "a.png", b"x" * 11, "image/png")).status_code == 422
    assert stored_files() == before


async def test_a_thumbnail_is_small_and_keeps_what_is_see_through(client, session, tmp_path):
    see_through = "color=red@0:s=640x640:d=1,format=yuva420p"
    video = make_media(tmp_path / "a.webm", see_through, "-c:v", "libvpx-vp9")
    asset = (await upload(client, "a.webm", video, "video/webm")).json()

    first, second = [await client.get(f"/assets/{asset['id']}/thumbnail") for _ in range(2)]
    assert first.content == second.content
    small = tmp_path / "small.png"
    small.write_bytes(first.content)
    info = await files.inspect(small, "image")
    assert (info.width, info.height) == (320, 320)
    command = ["ffmpeg", "-v", "error", "-i", small, "-f", "rawvideo", "-pix_fmt", "rgba", "-"]
    pixels = subprocess.run(command, capture_output=True, check=True).stdout
    assert pixels[3] == 0


async def test_there_is_no_thumbnail_of_a_sound(client, session, tmp_path):
    sound = make_media(tmp_path / "a.mp3", "sine=d=1")
    asset = (await upload(client, "a.mp3", sound, "audio/mpeg")).json()
    assert (await client.get(f"/assets/{asset['id']}/thumbnail")).status_code == 422
