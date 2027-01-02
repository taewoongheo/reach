"""The rules of the format that code can check.

Whether a line is any good is for a person to judge. These only catch what is plainly against the
format, so the person doesn't have to.
"""

import re
from collections.abc import Callable, Iterator
from itertools import pairwise

from app.making.ten_days.schema import Plan, Scene, Violation

# The prompt asks for 15. The reference episode has a line of 16, so that still passes.
MAX_WORDS = 16
MAX_MOTION_WORDS = 8

DAYS = ("day1", "day3", "day6", "day10", "cta")

# A phrase that must not appear in any line, and what to do instead.
BANNED = {
    r"hidden one": "Swolo 고유 문구라서 쓰지 않는다",
    r"hurts?|pain|painful|aches?|aching": "통증에 조언하는 것처럼 들린다. 느껴진다(feel)로 쓴다",
    r"grow|grows|grew|grown|growing|bigger": "근육이 커진다고 하지 않고 일하기 시작한다고 쓴다",
}

# Words that say nothing about what a line is about.
COMMON_WORDS = set(
    """a an and are as at be become becomes being but by do don't for from in into is it it's its
    just like not of on one or out over so stop stops than that the their them they they're thing
    things this to up what when where with you you're your""".split()
)


def check_plan(plan: Plan) -> list[Violation]:
    return [violation for rule in RULES for violation in rule(plan)]


def one_short_sentence(plan: Plan) -> Iterator[Violation]:
    for scene in plan.scenes:
        count = len(words(scene.line))
        if count > MAX_WORDS:
            yield broken(scene, f"대사가 {count}단어다. {MAX_WORDS}단어를 넘기지 않는다")
        if not re.fullmatch(r"[^.!?]+[.!?]", scene.line.strip()):
            yield broken(scene, "대사는 문장 하나이고 마침표나 물음표로 끝난다")


def no_banned_phrases(plan: Plan) -> Iterator[Violation]:
    for scene in plan.scenes:
        for pattern, reason in BANNED.items():
            found = re.search(rf"\b({pattern})\b", scene.line, re.IGNORECASE)
            if found:
                yield broken(scene, f'"{found.group()}"를 쓰지 않는다. {reason}')


def day3_answers_day1(plan: Plan) -> Iterator[Violation]:
    calm, motion = plan.scene("day3_calm"), plan.scene("day3_motion")
    if not topic_words(plan.scene("day1_problem").line) & topic_words(calm.line):
        yield broken(calm, "Day 1-1에서 신경 쓰던 것의 단어를 그대로 다시 불러야 한다")
    if len(words(motion.line)) > MAX_MOTION_WORDS:
        yield broken(motion, f"5단어 안팎으로 짧게 쓴다 (최대 {MAX_MOTION_WORDS}단어)")
    for scene in (calm, motion):
        if "now" in words(scene.line):
            yield broken(scene, 'Day 3에는 "now"를 쓰지 않는다')


def day6_shows_the_muscle_at_work(plan: Plan) -> Iterator[Violation]:
    muscle, learning = plan.scene("day6_muscle"), plan.scene("day6_learning")
    if muscle.shot != "close_up":
        yield broken(muscle, "그 근육의 클로즈업이어야 한다 (shot: close_up)")
    if learning.shot != "partial":
        yield broken(learning, "더 넓은 부분 샷이어야 한다 (shot: partial)")
    if muscle.camera_angle == learning.camera_angle:
        yield broken(learning, "Day 6-1과 다른 방향에서 찍는다")
    if {"learn", "learns", "teach", "teaches"}.isdisjoint(words(learning.line)):
        yield broken(learning, '"반복할 때마다 ~하는 법을 익힌다"로 쓴다 (learn 또는 teach)')


def glutes_stay_unlit(plan: Plan) -> Iterator[Violation]:
    for muscle in plan.muscles:
        if re.search(r"glut|butt", muscle, re.IGNORECASE):
            yield Violation(
                slot=None, message=f"{muscle}: 엉덩이는 바지에 가려지므로 칠할 근육에 넣지 않는다"
            )


def day10_ends_where_the_feeling_was(plan: Plan) -> Iterator[Violation]:
    feeling = plan.scene("day10_feeling")
    # Whole words, because "backward" says nothing about the back.
    said = f" {' '.join(words(feeling.line))} "
    missing = [part for part in plan.body_parts if f" {' '.join(words(part))} " not in said]
    if missing:
        yield broken(feeling, f"고정 문구의 부위({', '.join(missing)})를 이 대사에서 먼저 말한다")


def camera_changes_between_scenes(plan: Plan) -> Iterator[Violation]:
    # A card separates the days, so only scenes of the same day follow each other directly.
    for day in DAYS:
        scenes = [scene for scene in plan.scenes if scene.slot.startswith(f"{day}_")]
        for before, after in pairwise(scenes):
            if (before.shot, before.camera_angle) == (after.shot, after.camera_angle):
                yield broken(after, "앞 장면과 샷이나 카메라 방향이 달라야 한다")

    hook, motion = plan.scene("hook"), plan.scene("day3_motion")
    if hook.camera_angle == motion.camera_angle:
        yield broken(motion, "훅과 다른 방향에서 찍는다")


RULES: list[Callable[[Plan], Iterator[Violation]]] = [
    one_short_sentence,
    no_banned_phrases,
    day3_answers_day1,
    day6_shows_the_muscle_at_work,
    glutes_stay_unlit,
    day10_ends_where_the_feeling_was,
    camera_changes_between_scenes,
]


def broken(scene: Scene, message: str) -> Violation:
    return Violation(slot=scene.slot, message=message)


def words(line: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", line.lower().replace("’", "'"))


def topic_words(line: str) -> set[str]:
    """The words a line is about, with "hips" and "hip" counted as the same word."""
    return {word.removesuffix("s") for word in words(line) if word not in COMMON_WORDS}
