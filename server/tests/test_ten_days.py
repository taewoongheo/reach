import pytest
from pydantic import TypeAdapter, ValidationError

from app.making.ten_days.rules import check_plan
from app.making.ten_days.schema import Exercise, PlanDraft
from app.making.ten_days.template import build_plan, payoff
from tests.ten_days_samples import DEADLIFT


def broken_slots(draft: PlanDraft) -> list[str | None]:
    return [violation.slot for violation in check_plan(build_plan("deadlift", draft))]


def changed(slot: str, **values) -> PlanDraft:
    scene = getattr(DEADLIFT, slot).model_copy(update=values)
    return DEADLIFT.model_copy(update={slot: scene})


def test_the_reference_episode_follows_every_rule():
    plan = build_plan("deadlift", DEADLIFT)
    assert check_plan(plan) == []
    assert len(plan.scenes) == 11
    assert plan.scenes[0].line == "What happens after 10 deadlift days?"
    videos = [scene.slot for scene in plan.scenes if scene.form == "video"]
    assert videos == ["hook", "day3_motion", "day6_learning", "cta_follow"]


@pytest.mark.parametrize(
    ("slot", "values"),
    [
        ("day1_cue", {"line": "Keep your back flat, " + "very " * 13 + "flat."}),
        ("day1_cue", {"line": "Back flat. Bar close."}),
        ("day1_cue", {"line": "Keep it flat or your back hurts."}),
        ("day3_calm", {"line": "Everything feels calm."}),
        ("day3_motion", {"line": "Now they become one pull."}),
        ("day3_motion", {"line": "They all come together into one single smooth pull."}),
        ("day3_motion", {"camera_angle": "front_three_quarter"}),
        ("day6_muscle", {"shot": "full"}),
        ("day6_learning", {"line": "They can tighten first."}),
        ("day6_learning", {"camera_angle": "back"}),
        ("day10_feeling", {"line": "You feel the weight of the bar in your legs."}),
        ("day10_feeling", {"line": "You feel the weight pull backward through your legs."}),
    ],
)
def test_each_rule_names_the_scene_that_breaks_it(slot, values):
    assert broken_slots(changed(slot, **values)) == [slot]


def test_glutes_must_not_be_painted():
    draft = DEADLIFT.model_copy(update={"muscles": ["gluteus maximus"]})
    assert broken_slots(draft) == [None]


@pytest.mark.parametrize(
    ("body_parts", "line"),
    [
        (["legs", "back"], "Your legs and back finally get to work."),
        (["legs"], "Your legs finally get to work."),
        (["back"], "Your back finally gets to work."),
        (["feet"], "Your feet finally get to work."),
    ],
)
def test_the_payoff_agrees_with_its_subject(body_parts, line):
    assert payoff(body_parts, "").line == line


@pytest.mark.parametrize("name", ["deadlift", "Single-leg  Romanian deadlift ", "a b c d e f g h"])
def test_an_exercise_name_goes_into_the_hook(name):
    exercise = TypeAdapter(Exercise).validate_python(name)
    assert check_plan(build_plan(exercise, DEADLIFT)) == []


@pytest.mark.parametrize("name", ["데드리프트", "push-up!", "a b c d e f g h i", ""])
def test_an_exercise_name_that_cannot_be_said_in_the_hook_is_refused(name):
    with pytest.raises(ValidationError):
        TypeAdapter(Exercise).validate_python(name)
