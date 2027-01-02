"""The deadlift episode, which is the format's reference and must pass every rule."""

from app.making.ten_days.schema import (
    CameraAngle,
    CameraHeight,
    PlanDraft,
    SceneDraft,
    Shot,
    StuckPoint,
    StuckPointOptions,
)


def scene(line: str, shot: Shot, angle: CameraAngle, height: CameraHeight) -> SceneDraft:
    return SceneDraft(
        line=line,
        meaning="뜻",
        shot=shot,
        camera_angle=angle,
        camera_height=height,
        picture="화면",
    )


STUCK_POINTS = StuckPointOptions(
    options=[
        StuckPoint(
            title=title,
            beginner_words="Am I even doing this right?",
            why_it_resonates="공감",
            cue="Keep your back flat",
        )
        for title in ("맞는지 모르겠다", "허리에만 느껴진다", "무섭다")
    ],
    recommended=0,
)

DEADLIFT = PlanDraft(
    muscles=["erector spinae", "hamstrings"],
    body_parts=["legs", "back"],
    day1_problem=scene(
        "You're not sure it's right, so you check your hips, your back and the bar.",
        "full",
        "side",
        "from_above",
    ),
    day1_cue=scene("Keep your back flat and the bar on your legs.", "partial", "side", "hip"),
    day3_calm=scene(
        "Hips, back and bar stop being three things.", "full", "back_three_quarter", "hip"
    ),
    day3_motion=scene("They become one pull.", "full", "side", "knee"),
    day6_muscle=scene(
        "Two columns of muscle along your spine lock your back flat, like a door.",
        "close_up",
        "back",
        "chest",
    ),
    day6_learning=scene(
        "With every pull, they learn to tighten first.", "partial", "back_three_quarter", "chest"
    ),
    day10_feeling=scene(
        "You feel the weight of the bar from your legs all the way up your back.",
        "full",
        "side",
        "from_below",
    ),
    day10_payoff_picture="끝까지 일어선 자세",
)
