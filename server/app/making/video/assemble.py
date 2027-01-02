"""Turn an approved plan, its voice and its pictures into the first edit of the video.

The voice decides all the times: a scene begins when its first word is said and stays until the next
line begins. A scene without a picture gets a placeholder that says what should be there.
"""

import uuid
from collections.abc import Iterator
from typing import Literal, TypedDict

from app.making.production.pictures.shots import LIT, Shot
from app.making.production.voice.narration import Narration, SpokenLine
from app.making.ten_days.schema import Plan, Scene, Slot
from app.making.video.document import (
    AudioLayer,
    ImageLayer,
    Layer,
    ShapeLayer,
    TextLayer,
    VideoDocument,
    VideoLayer,
)
from app.tables import AssetRow

FPS = 30
WIDTH, HEIGHT = 1080, 1920

# The look of the first published episode.
ROOM, FLOOR, INK = "#93C5E3", "#86BAD9", "#17303B"
FLOOR_TOP = 1440
PANEL, MUSCLE = "#B4D7EC", "#F2994A"

CAPTION_SIZE, CARD_SIZE = 178, 330
# In Oswald, a letter is about half as wide as it is high.
LETTER_WIDTH = 0.5
CAPTION_WIDTH = 1000
CAPTION_TOP, CAPTION_UNDER_THE_BODY = 262, 1330
CAPTION_TOPS: dict[Slot, int] = {"cta_follow": 1400, "cta_start": 172}

# A body that is cut anyway may be larger than the screen.
CUT_BODY_WIDTH = 1242
# The middle of a picture is a little below the middle of the screen, to make room for the caption.
PICTURE_MIDDLE = HEIGHT / 2 + 120
HIGHEST_PICTURE = 450


class Timing(TypedDict):
    """When a layer is on the screen, in frames."""

    start: int
    duration: int


class Box(TypedDict):
    """Where a picture is, and how it fills that place."""

    x: float
    y: float
    width: float
    height: float
    fit: Literal["cover", "contain"]


def assemble(
    plan: Plan,
    narration: Narration,
    shots: dict[Slot, Shot],
    pictures: dict[Slot, uuid.UUID],
    files: dict[uuid.UUID, AssetRow],
) -> VideoDocument:
    # All captions are copies of one element, and so are all cards.
    captions, cards = uuid.uuid4(), uuid.uuid4()
    layers: list[Layer] = [room_floor(round(narration.end * FPS))]
    later = [round(line.word_starts[0] * FPS) for line in narration.lines[1:]]
    # The voice begins a moment after the video, which must not begin with an empty room.
    starts, ends = [0, *later], [*later, round(narration.end * FPS)]
    for line, start, end in zip(narration.lines, starts, ends, strict=True):
        timing: Timing = {"start": start, "duration": max(1, end - start)}
        if line.is_card:
            layers.append(card(line, timing, cards))
            continue
        cut_edges = shots[line.slot].cut_edges if line.slot in shots else []
        if line.slot in pictures:
            asset = files[pictures[line.slot]]
            layers.append(picture(line.slot, asset, place(asset, cut_edges), timing))
        else:
            layers.extend(placeholder(plan.scene(line.slot), timing))
        layers.append(caption(line, caption_top(line.slot, cut_edges), timing, captions))
    if narration.asset_id:
        layers.append(voice(files[narration.asset_id]))
    return VideoDocument(width=WIDTH, height=HEIGHT, fps=FPS, background_color=ROOM, layers=layers)


def room_floor(duration: int) -> ShapeLayer:
    return ShapeLayer(
        name="floor",
        duration=duration,
        y=FLOOR_TOP,
        width=WIDTH,
        height=HEIGHT - FLOOR_TOP,
        color=FLOOR,
        stroke_color=FLOOR,
    )


def card(line: SpokenLine, timing: Timing, element_id: uuid.UUID) -> TextLayer:
    """ "Day one." is said while "Day" and "One" fill the screen."""
    return TextLayer(
        name=f"{line.slot} card",
        element_id=element_id,
        **timing,
        y=560,
        width=WIDTH,
        height=800,
        text=line.text.rstrip(".").title().replace(" ", "\n"),
        font_family="Oswald",
        font_size=CARD_SIZE,
        line_height=1.1,
        color=INK,
    )


def caption(line: SpokenLine, top: int, timing: Timing, element_id: uuid.UUID) -> TextLayer:
    """One word at a time, each at the moment it is said."""
    longest = max(len(word) for word in line.words)
    size = min(CAPTION_SIZE, int(CAPTION_WIDTH / (longest * LETTER_WIDTH)))
    return TextLayer(
        name=f"{line.slot} caption",
        element_id=element_id,
        **timing,
        x=(WIDTH - CAPTION_WIDTH) / 2,
        y=top,
        width=CAPTION_WIDTH,
        height=230,
        text=line.text,
        font_family="Oswald",
        font_size=size,
        color=INK,
        padding_x=0,
        word_starts=[max(0, round(at * FPS) - timing["start"]) for at in line.word_starts],
    )


def caption_top(slot: Slot, cut_edges: list[str]) -> int:
    # A body that is cut by the top edge fills the place where the caption usually is.
    body_at_the_top = "top" in cut_edges and "bottom" not in cut_edges
    return CAPTION_TOPS.get(slot, CAPTION_UNDER_THE_BODY if body_at_the_top else CAPTION_TOP)


def picture(slot: Slot, asset: AssetRow, box: Box, timing: Timing) -> Layer:
    if asset.kind == "image":
        return ImageLayer(name=slot, asset_id=asset.id, **box, **timing)
    frames = frames_of(asset)
    loop = timing["duration"] > frames
    return VideoLayer(
        name=slot, asset_id=asset.id, **box, **timing, source_frames=frames, loop=loop, volume=0
    )


def place(asset: AssetRow, cut_edges: list[str]) -> Box:
    """Where a picture goes. Where the body is cut, the picture must touch the edge of the screen.

    Otherwise a chest would end in the air.
    """
    if (asset.width, asset.height) == (WIDTH, HEIGHT) or {"top", "bottom"} <= set(cut_edges):
        return {"x": 0, "y": 0, "width": WIDTH, "height": HEIGHT, "fit": "cover"}

    assert asset.width and asset.height  # only a sound has no size
    width = CUT_BODY_WIDTH if cut_edges else WIDTH
    height = width * asset.height / asset.width
    if "top" in cut_edges:
        y = 0
    elif "bottom" in cut_edges:
        y = HEIGHT - height
    else:
        y = max(HIGHEST_PICTURE, PICTURE_MIDDLE - height / 2)
    return {"x": (WIDTH - width) / 2, "y": y, "width": width, "height": height, "fit": "contain"}


def voice(asset: AssetRow) -> AudioLayer:
    frames = frames_of(asset)
    return AudioLayer(name="voice", asset_id=asset.id, duration=frames, source_frames=frames)


def frames_of(asset: AssetRow) -> int:
    assert asset.duration_seconds is not None  # only a picture has no length
    return max(1, int(asset.duration_seconds * FPS))


def placeholder(scene: Scene, timing: Timing) -> Iterator[Layer]:
    yield ShapeLayer(
        name=f"{scene.slot} panel",
        **timing,
        x=140,
        y=560,
        width=800,
        height=1000,
        color=PANEL,
        stroke_color=PANEL,
        border_radius=40,
    )
    yield ShapeLayer(
        name=f"{scene.slot} figure",
        **timing,
        x=390,
        y=640,
        width=300,
        height=300,
        shape="ellipse" if scene.form == "image" else "triangle",
        color=MUSCLE if scene.slot in LIT else INK,
        stroke_color=MUSCLE if scene.slot in LIT else INK,
    )
    yield TextLayer(
        name=f"{scene.slot} note",
        **timing,
        x=180,
        y=1010,
        width=720,
        height=500,
        text=f"{scene.form} · {scene.shot} · {scene.camera_angle}\n\n{scene.picture}",
        font_size=36,
        font_weight=500,
        line_height=1.4,
        color=INK,
    )
