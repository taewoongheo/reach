"""What to ask the picture model for, scene by scene.

The language model describes what is different in each scene. Everything that must be the same in
all of them (the character, the shorts, the background) is added here, word for word, so it can't
drift from one scene to the next.
"""

import re
import uuid
from pathlib import Path
from typing import Literal, cast

from pydantic import BaseModel, Field, model_validator

from app.config import settings
from app.engine.llm.client import LLMClient
from app.engine.llm.prompts import load_prompt
from app.making.production.pictures.muse import Ratio
from app.making.production.voice.narration import Narration
from app.making.ten_days.schema import Plan, Scene, SceneForm, Slot

PROMPTS = Path(__file__).parent / "prompts"

# Muscles are lit from Day 6 on. The two closing scenes are the same files in every episode.
LIT: set[Slot] = {"day6_muscle", "day6_learning", "day10_feeling", "day10_payoff"}
CLOSING: set[Slot] = {"cta_follow", "cta_start"}

RATIO_WORDS: dict[Ratio, str] = {"1:1": "Square 1:1.", "3:4": "Portrait 3:4."}

LOOKS = "The character looks exactly as in @Image1, including body proportions."
ONE_MOVEMENT = (
    "The movement starts right away, is complete after {seconds:.1f} seconds, and the end position"
    " is held until the clip ends. Static camera, one continuous shot, no cuts. No music, no voice."
)
SHORTS = "The black shorts stay on, solid and opaque."
UNLIT = "No muscles are highlighted."
LIT_LIKE = (
    "Only {muscles} are lit in orange, painted on the surface of the skin exactly the way lit"
    " muscles look in @Image3 and @Image4. The orange stops at the waistband and starts again below"
    " the hem of the shorts. All other skin stays solid, opaque and unlit, as in @Image1."
)
BACKGROUND = (
    "Solid flat magenta chroma key background (#FF00FF), one uniform color edge to edge."
    " No gradient, no vignette, no floor, no horizon, no shadow, no magenta reflections on the"
    " character. No text, no lines, no arrows."
)


class ShotDraft(BaseModel):
    """The part of a scene that the language model writes, in English."""

    ratio: Ratio = Field(description="3:4 only for a standing figure seen from the side, else 1:1")
    framing: str = Field(description="What is inside the frame, and where its edges cut")
    cut_edges: list[Literal["top", "bottom", "left", "right"]] = Field(
        description="The edges of the frame that cut through the body. Empty for a full body"
    )
    camera: str = Field(description="Where the camera is, and which way the character faces")
    action: str = Field(description="The pose, or the one movement of a video from start to end")
    lit_muscles: str = Field(
        description="From Day 6 on: the lit muscles and where they are. Before that: empty"
    )


class EpisodeDraft(BaseModel):
    equipment: str = Field(
        description="One sentence about the equipment: parts, number, size, colors. Used in every"
        " scene that shows it. Empty when the exercise needs none"
    )
    hook: ShotDraft
    day1_problem: ShotDraft
    day1_cue: ShotDraft
    day3_calm: ShotDraft
    day3_motion: ShotDraft
    day6_muscle: ShotDraft
    day6_learning: ShotDraft
    day10_feeling: ShotDraft
    day10_payoff: ShotDraft

    def shots(self) -> dict[Slot, ShotDraft]:
        # Every field except the equipment has the name of a slot.
        by_name = {name: shot for name, shot in self if isinstance(shot, ShotDraft)}
        return cast(dict[Slot, ShotDraft], by_name)

    @model_validator(mode="after")
    def muscles_are_lit_from_day_6_on(self):
        for slot, shot in self.shots().items():
            if bool(shot.lit_muscles.strip()) != (slot in LIT):
                must_be = "given" if slot in LIT else "empty"
                raise ValueError(f"{slot}: lit_muscles must be {must_be}")
            if re.search(r"glut|buttock", shot.lit_muscles, re.IGNORECASE):
                raise ValueError(f"{slot}: the shorts cover the glutes, so they are never lit")
        return self


class Shot(BaseModel):
    """A scene that is ready to be ordered."""

    form: SceneForm
    prompt: str
    ratio: Ratio
    # Which sides of the picture have to touch the edge of the screen, because the body ends there.
    cut_edges: list[str]


async def write_shots(
    llm: LLMClient, plan: Plan, narration: Narration, *, step_id: uuid.UUID | None = None
) -> dict[Slot, Shot]:
    scenes = [
        scene.model_dump_json(exclude={"meaning", "marks"})
        for scene in plan.scenes
        if scene.slot not in CLOSING
    ]
    draft = await llm.ask(
        EpisodeDraft,
        purpose="write_shots",
        model=settings.planner_model,
        system=load_prompt(PROMPTS / "system.md"),
        prompt=load_prompt(
            PROMPTS / "write_shots.md",
            exercise=plan.exercise,
            muscles=", ".join(plan.muscles),
            scenes="\n".join(scenes),
        ),
        step_id=step_id,
    )
    return {
        slot: Shot(
            form=plan.scene(slot).form,
            prompt=compose(plan.scene(slot), shot, draft.equipment, narration.seconds_of(slot)),
            ratio=shot.ratio,
            cut_edges=list(shot.cut_edges),
        )
        for slot, shot in draft.shots().items()
    }


def compose(scene: Scene, shot: ShotDraft, equipment: str, seconds: float) -> str:
    """The whole prompt of a scene, from the general to the particular.

    `seconds` is how long the scene is on the screen, which is often shorter than the shortest video
    the model makes. So the movement has to be over by then.
    """
    is_video = scene.form == "video"
    muscles = shot.lit_muscles.strip().rstrip(".")
    parts = [
        introduce_references(scene.slot),
        RATIO_WORDS[shot.ratio],
        shot.framing,
        LOOKS,
        shot.camera,
        shot.action,
        ONE_MOVEMENT.format(seconds=seconds) if is_video else "Single pose only.",
        # A close-up shows only muscles. What the prompt names tends to appear, wanted or not.
        "" if scene.shot == "close_up" else equipment,
        LIT_LIKE.format(muscles=muscles) if muscles else UNLIT,
        SHORTS,
        BACKGROUND,
    ]
    return " ".join(part.strip() for part in parts if part.strip())


def introduce_references(slot: Slot) -> str:
    """Say what each picture that goes along is for, in the order `scenes.py` sends them."""
    text = "@Image1 is the turnaround of the character. @Image2 shows his head and sunglasses."
    if slot in LIT:
        text += (
            " @Image3 and @Image4 show only how lit muscles look: ignore their poses, framing and"
            " which muscles are lit."
        )
    if slot in LIT and slot != "day10_payoff":
        text += " @Image5 is this episode's own picture of the lit muscles: match their shape."
    return text
