"""Finds what a sentence says about how much more one side got, such as "twice" or "40% more"."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

WORDS = "one two three four five six seven eight nine ten eleven twelve thirteen".split()
# Not "twice a week".
NOT_HOW_OFTEN = r"(?! (?:a|per|each|every|weekly|daily)\b)"
# What comes after a number that compares, as in "1.4 times the growth".
TIMES = rf"(?: times|x|[- ]fold)\b{NOT_HOW_OFTEN}"
NUMBER = r"\d+(?:\.\d+)?"

FIXED = {"twice": 2, "doubl": 2, "halved": 2, "tripl": 3, "half again": 1.5}
FIXED_CLAIM = re.compile(rf"\b(twice|doubl|halved|tripl|half again)\w*\b{NOT_HOW_OFTEN}", re.I)
TIMES_CLAIM = re.compile(rf"\b({NUMBER}|{'|'.join(WORDS)}){TIMES}", re.I)
PERCENT_CLAIM = re.compile(rf"\b({NUMBER})(?:%| percent) (more|less|fewer)\b", re.I)

# A claim may be a little above the truth, as in "almost five times" for 4.5, and further below it,
# as in "more than twice" for 2.75.
LEAST, MOST = 0.88, 1.4


@dataclass(frozen=True)
class Claim:
    text: str
    # How many times the smaller side the larger one is. "36% less" is 1.56 times.
    ratio: float

    def fits(self, ratio: float) -> bool:
        # Below 2 only the part above 1 says something: 1.05 is close to 1.2, but 5% not to 20%.
        base = 1 if self.ratio < 2 else 0
        return LEAST <= (ratio - base) / (self.ratio - base) <= MOST


def claims_in(text: str) -> Iterator[Claim]:
    for match in FIXED_CLAIM.finditer(text):
        yield Claim(match[0], FIXED[match[1].lower()])
    for match in TIMES_CLAIM.finditer(text):
        number = match[1].lower()
        ratio = WORDS.index(number) + 1 if number in WORDS else float(number)
        if ratio > 1:
            yield Claim(match[0], ratio)
    for match in PERCENT_CLAIM.finditer(text):
        share = float(match[1]) / 100
        if match[2].lower() == "more" and share > 0:
            yield Claim(match[0], 1 + share)
        elif 0 < share < 1:
            yield Claim(match[0], 1 / (1 - share))
