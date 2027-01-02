"""The parts of an episode that are the same every time."""

from app.making.ten_days.schema import Plan, PlanDraft, Scene, SceneDraft, SceneForm, Slot

# Only scenes about movement are videos. The order here is the order in the episode.
SCENE_FORMS: dict[Slot, SceneForm] = {
    "hook": "video",
    "day1_problem": "image",
    "day1_cue": "image",
    "day3_calm": "image",
    "day3_motion": "video",
    "day6_muscle": "image",
    "day6_learning": "video",
    "day10_feeling": "image",
    "day10_payoff": "image",
    "cta_follow": "video",
    "cta_start": "image",
}


def build_plan(exercise: str, draft: PlanDraft) -> Plan:
    """Combine what the model wrote with the scenes the format fixes."""
    drafts: dict[Slot, SceneDraft] = {
        "hook": hook(exercise),
        "day1_problem": draft.day1_problem,
        "day1_cue": draft.day1_cue,
        "day3_calm": draft.day3_calm,
        "day3_motion": draft.day3_motion,
        "day6_muscle": draft.day6_muscle,
        "day6_learning": draft.day6_learning,
        "day10_feeling": draft.day10_feeling,
        "day10_payoff": payoff(draft.body_parts, draft.day10_payoff_picture),
        "cta_follow": CTA_FOLLOW,
        "cta_start": CTA_START,
    }
    return Plan(
        exercise=exercise,
        muscles=draft.muscles,
        body_parts=draft.body_parts,
        scenes=[
            Scene(slot=slot, form=form, **drafts[slot].model_dump())
            for slot, form in SCENE_FORMS.items()
        ],
    )


def hook(exercise: str) -> SceneDraft:
    return SceneDraft(
        line=f"What happens after 10 {exercise} days?",
        meaning=f"{exercise}, 10번 하면 어떻게 될까?",
        shot="full",
        camera_angle="front_three_quarter",
        camera_height="eye",
        picture="그 운동을 하는 모습",
    )


def payoff(body_parts: list[str], picture: str) -> SceneDraft:
    subject = " and ".join(body_parts)
    # "Your legs get to work", but "your back gets to work".
    plural = len(body_parts) > 1 or subject == "feet" or subject.endswith("s")
    return SceneDraft(
        line=f"Your {subject} finally {'get' if plural else 'gets'} to work.",
        meaning=f"{subject}: 드디어 일하기 시작한다",
        shot="full",
        camera_angle="back",
        camera_height="from_below",
        picture=picture,
    )


CTA_FOLLOW = SceneDraft(
    line="You just followed LIFT CODE.",
    meaning="LIFT CODE를 팔로우했다",
    shot="partial",
    camera_angle="front",
    camera_height="eye",
    picture="도구 없이 엄지 척",
)
CTA_START = SceneDraft(
    line="Now start day one in the app.",
    meaning="이제 앱에서 첫날을 시작해라",
    shot="close_up",
    camera_angle="front",
    camera_height="eye",
    picture="도구 없이 폰을 내민다",
    marks="폰 화면에 실제 앱 화면 합성",
)
