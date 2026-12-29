"""Turn an approved plan into the first edit of the video.

Nothing is generated yet, so every scene gets a placeholder: a coloured panel that says what should
be there. A scene that has a real picture uses it instead.
"""

from collections.abc import Iterator

from app.planning.schema import Plan, Scene, Slot
from app.video.document import Layer, ShapeLayer, TextLayer, VideoDocument

FPS = 30
WIDTH, HEIGHT = 1080, 1920

CARD_FRAMES = 24
CARDS: dict[Slot, str] = {
    "day1_problem": "Day One",
    "day3_calm": "Day Three",
    "day6_muscle": "Day Six",
    "day10_feeling": "Day Ten",
}

# Measured from the first published episode: 106 words in 34.8 seconds, cards included.
WORDS_PER_SECOND = 3.3
MIN_SCENE_FRAMES = 45

INK, PAPER, MUSCLE = "#111111", "#F4F2EE", "#F2994A"
PANEL_COLORS = {"image": "#D9D5CC", "video": "#C3CEDA"}


def assemble(plan: Plan) -> VideoDocument:
    layers: list[Layer] = []
    start = 0
    for scene in plan.scenes:
        if scene.slot in CARDS:
            layers.append(card(CARDS[scene.slot], start))
            start += CARD_FRAMES
        duration = scene_frames(scene.line)
        layers.extend(placeholder(scene, start, duration))
        layers.append(caption(scene, start, duration))
        start += duration
    return VideoDocument(width=WIDTH, height=HEIGHT, fps=FPS, background_color=PAPER, layers=layers)


def scene_frames(line: str) -> int:
    """How long a scene lasts, which is as long as its line takes to say."""
    return max(MIN_SCENE_FRAMES, round(len(line.split()) / WORDS_PER_SECOND * FPS))


def card(title: str, start: int) -> TextLayer:
    return TextLayer(
        name=title,
        start=start,
        duration=CARD_FRAMES,
        x=0,
        y=840,
        width=WIDTH,
        height=240,
        text=title,
        font_family="Oswald",
        font_size=170,
        color=INK,
    )


def caption(scene: Scene, start: int, duration: int) -> TextLayer:
    return TextLayer(
        name=f"{scene.slot} caption",
        start=start,
        duration=duration,
        x=90,
        y=1400,
        width=WIDTH - 180,
        height=330,
        text=scene.line,
        font_size=68,
        font_weight=800,
        color=INK,
    )


def placeholder(scene: Scene, start: int, duration: int) -> Iterator[Layer]:
    timing = {"start": start, "duration": duration}
    yield ShapeLayer(
        name=f"{scene.slot} panel",
        **timing,
        x=140,
        y=300,
        width=800,
        height=1000,
        color=PANEL_COLORS[scene.form],
        border_radius=40,
    )
    # Muscles are painted from Day 6 on, and the placeholder shows that too.
    painted = scene.slot.startswith(("day6", "day10"))
    yield ShapeLayer(
        name=f"{scene.slot} figure",
        **timing,
        x=390,
        y=400,
        width=300,
        height=300,
        shape="ellipse" if scene.form == "image" else "triangle",
        color=MUSCLE if painted else INK,
    )
    yield TextLayer(
        name=f"{scene.slot} note",
        **timing,
        x=180,
        y=780,
        width=720,
        height=460,
        text=f"{scene.form} · {scene.shot} · {scene.camera_angle}\n\n{scene.picture}",
        font_size=36,
        font_weight=500,
        line_height=1.4,
        color=INK,
    )
