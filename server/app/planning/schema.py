"""What a plan is made of.

The language model fills in a `PlanDraft`. Everything the format already fixes (the hook, the calls
to action, which scenes are videos) is added by `template.build_plan`, so the model can't get it
wrong.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

# English, because the name goes into the lines of the video. With more than eight words the hook
# would be too long to say, and no rewriting could fix that.
Exercise = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=60,
        pattern=r"^[A-Za-z][A-Za-z-]*( +[A-Za-z-]+){0,7}$",
    ),
]
Slot = Literal[
    "hook",
    "day1_problem",
    "day1_cue",
    "day3_calm",
    "day3_motion",
    "day6_muscle",
    "day6_learning",
    "day10_feeling",
    "day10_payoff",
    "cta_follow",
    "cta_start",
]
SceneForm = Literal["image", "video"]
Shot = Literal["full", "partial", "close_up"]
CameraAngle = Literal["front", "front_three_quarter", "side", "back_three_quarter", "back"]
CameraHeight = Literal["from_above", "eye", "chest", "hip", "knee", "from_below"]


class StuckPoint(BaseModel):
    """A place where beginners of one exercise get stuck. Day 1 of the video is built on it."""

    title: str = Field(description="막힘을 한국어 한 줄로")
    beginner_words: str = Field(description="초보가 실제로 말할 법한 영어 한 문장")
    why_it_resonates: str = Field(description="누가 왜 공감하는지 한국어 한두 문장")
    cue: str = Field(description="이 막힘에 가장 흔하게 쓰는 기본 큐 1~2개, 영어")


class StuckPointOptions(BaseModel):
    options: list[StuckPoint] = Field(min_length=3, max_length=3)
    recommended: int = Field(ge=0, le=2, description="options에서 가장 좋은 후보의 번호 (0부터)")


class SceneDraft(BaseModel):
    line: str = Field(description="영어 대사 한 문장")
    meaning: str = Field(description="대사의 뜻, 한국어")
    shot: Shot
    camera_angle: CameraAngle
    camera_height: CameraHeight
    picture: str = Field(description="화면에 보이는 것, 한국어로 짧게")
    marks: str = Field(default="", description="편집에서 얹을 표시, 한국어. 없으면 빈 문자열")


class PlanDraft(BaseModel):
    muscles: list[str] = Field(
        min_length=1,
        description="주황으로 칠할 근육의 영어 이름. 첫 번째는 Day 6에 클로즈업할 근육",
    )
    body_parts: list[str] = Field(
        min_length=1,
        max_length=2,
        description="고정 문구에 넣을 부위, 영어 일상어 소문자. 예: legs, back",
    )
    day1_problem: SceneDraft
    day1_cue: SceneDraft
    day3_calm: SceneDraft
    day3_motion: SceneDraft
    day6_muscle: SceneDraft
    day6_learning: SceneDraft
    day10_feeling: SceneDraft
    # The line of this scene is fixed by the format, so only its picture is asked for.
    day10_payoff_picture: str = Field(description="Day 10-2 화면에 보이는 것, 한국어로 짧게")


class Scene(SceneDraft):
    slot: Slot
    form: SceneForm


class Plan(BaseModel):
    exercise: str
    muscles: list[str]
    body_parts: list[str]
    scenes: list[Scene]

    def scene(self, slot: Slot) -> Scene:
        return next(scene for scene in self.scenes if scene.slot == slot)


class Violation(BaseModel):
    """A rule the plan breaks. The message is read by the user and by the model that fixes it."""

    slot: Slot | None
    message: str
