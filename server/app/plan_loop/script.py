"""Writes the script from the evidence, and checks what code can check."""

import re
import uuid
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from itertools import groupby, permutations
from typing import Literal

from pydantic import BaseModel, create_model

from app.config import settings
from app.formats.schema import Format, Search, Slot
from app.llm.client import LLMClient
from app.plan_loop.prompts import prompt, quoted
from app.plan_loop.state import Evidence, Line, Problem

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
HANGUL = re.compile("[\u3131-\u318e\uac00-\ud7a3]")
# How far a number in the script may be from the one in its source.
ROUNDING = 0.5
# What comes after a number that compares, as in "1.4 times the growth", but not "3 times a week".
TIMES = re.compile(r"(?: times|x|[- ]fold)\b(?! (?:a|per|each|every)\b)")
# Such a number may be this share away from the right one.
TIMES_ROUNDING = 0.1


class Draft(BaseModel):
    """The writer gets a stricter version of this, with the slots and labels of the format."""

    lines: list[Line]
    labels: BaseModel
    missing: str | None


async def write(
    llm: LLMClient,
    format: Format,
    topic: str,
    evidence: Sequence[Evidence],
    *,
    previous: Sequence[Line] | None = None,
    problem: str | None = None,
    feedback: str | None = None,
    step_id: uuid.UUID | None = None,
) -> Draft:
    """Write all lines at once, or write `previous` again because of a problem or feedback."""
    request = prompt(
        "write_script",
        topic=topic,
        style=format.style,
        slots="\n".join(map(_describe_slot, format.slots)),
        labels="\n".join(f"- {label.name}: {', '.join(label.options)}" for label in format.labels),
        evidence="\n\n".join(_describe_search(search, evidence) for search in format.searches),
    )
    if previous and (problem or feedback):
        request += prompt(
            "rewrite_script",
            previous="\n".join(f"{line.slot}: {line.text} {line.evidence}" for line in previous),
            reasons="\n".join(f"- {reason}" for reason in (problem, feedback) if reason),
        )
    return await llm.ask(
        _draft_of(format),
        purpose="write_script",
        model=settings.planner_model,
        system=prompt("system"),
        prompt=request,
        step_id=step_id,
    )


def check(
    format: Format, lines: Sequence[Line], evidence: Sequence[Evidence], missing: str | None
) -> Problem | None:
    """What makes the script unusable, or None."""
    written = {line.slot: line for line in lines if line.text.strip()}
    for slot in format.slots:
        if slot.required and slot.name not in written:
            return Problem(can_be_fixed=False, message=missing or f"{slot.title}에 쓸 자료가 없음")
    mistakes = [
        *_repeated_slots(lines),
        *_lines_in_korean(written.values()),
        *_unknown_evidence(written.values(), evidence),
        *_facts_without_evidence(format, written, evidence),
        *_mixed_sources(format, written, evidence),
    ]
    return Problem(can_be_fixed=True, message="\n".join(mistakes)) if mistakes else None


def _repeated_slots(lines: Sequence[Line]) -> Iterator[str]:
    for slot, count in Counter(line.slot for line in lines).items():
        if count > 1:
            yield f"{slot} is there {count} times. Every part is one line."


def _lines_in_korean(lines: Iterable[Line]) -> Iterator[str]:
    for line in lines:
        if HANGUL.search(line.text):
            yield f"{line.slot} is in Korean. The whole script has to be in English."


def _unknown_evidence(lines: Iterable[Line], evidence: Sequence[Evidence]) -> Iterator[str]:
    known = {item.number for item in evidence}
    for line in lines:
        if unknown := sorted(set(line.evidence) - known):
            yield f"{line.slot} names evidence that does not exist: {unknown}."


def _facts_without_evidence(
    format: Format, written: Mapping[str, Line], evidence: Sequence[Evidence]
) -> Iterator[str]:
    """A fact needs evidence, and its numbers must be in what the source says.

    Only what was found for this slot counts. Two numbers in someone's comment are no study.
    """
    for slot in format.slots:
        line = written.get(slot.name)
        if line is None or not slot.is_fact:
            continue
        searches = {search.name for search in format.searches if slot.name in search.slots}
        sources = {item.number: item.source_id for item in evidence if item.search in searches}
        used = {sources[number] for number in line.evidence if number in sources}
        if not used:
            yield f"{slot.name} states a fact but names no evidence that was found for it."
            continue
        texts = (item.text for item in evidence if sources.get(item.number) in used)
        for number in _unfounded_numbers(line.text, " ".join(texts)):
            yield f"{slot.name} says {number:g}, but its source does not have that number."


def _unfounded_numbers(text: str, source: str) -> Iterator[float]:
    said, said_times = _numbers_in(text)
    known, known_times = _numbers_in(source)
    for number in said:
        # "Plus 10" is fine for 9.6 or 10.4.
        if all(abs(number - other) > ROUNDING for other in known):
            yield number
    # The source may not say "1.4 times" itself. Then it follows from two numbers in the same line.
    ratios = [one / other for one, other in permutations(said, 2) if other]
    for number in said_times:
        if all(abs(number - other) > TIMES_ROUNDING * other for other in [*known_times, *ratios]):
            yield number


def _mixed_sources(
    format: Format, written: Mapping[str, Line], evidence: Sequence[Evidence]
) -> Iterator[str]:
    sources = {item.number: item.source_id for item in evidence}
    for search in format.searches:
        lines = [written[name] for name in search.slots if name in written]
        used = {sources[number] for line in lines for number in line.evidence if number in sources}
        if search.one_source and len(used) > 1:
            yield f"{', '.join(search.slots)} must all come from one and the same source."


def _numbers_in(text: str) -> tuple[list[float], list[float]]:
    """The numbers that were measured or counted, and those that say how many times more."""
    counted, times = [], []
    for match in NUMBER.finditer(text):
        numbers = times if TIMES.match(text, match.end()) else counted
        numbers.append(float(match[0].replace(",", "")))
    return counted, times


def _draft_of(format: Format) -> type[Draft]:
    """A line for a slot that doesn't exist, or an unknown label, is not a valid answer."""
    slots = Literal[*(slot.name for slot in format.slots)]
    line = create_model("DraftLine", __base__=Line, slot=(slots, ...))
    options = {label.name: (Literal[*label.options], ...) for label in format.labels}
    return create_model(
        "Draft",
        __base__=Draft,
        lines=(list[line], ...),
        labels=(create_model("Labels", **options), ...),
    )


def _describe_slot(slot: Slot) -> str:
    notes = " It states facts, so it is only written from evidence." if slot.is_fact else ""
    examples = "".join(f'\n  - "{example}"' for example in slot.examples)
    return f"- {slot.name}: {slot.job}{notes}{examples}"


def _describe_search(search: Search, evidence: Sequence[Evidence]) -> str:
    """The texts one search brought. Those of one source stand together under its title."""
    found = [item for item in evidence if item.search == search.name]
    heading = f"## For {', '.join(search.slots)}"
    if not search.one_source:
        return "\n".join([heading, *map(_describe_item, found)])
    # Sources stay in the order in which the search found them.
    places = {item.source_id: place for place, item in reversed(list(enumerate(found)))}
    found.sort(key=lambda item: places[item.source_id])
    blocks = [heading]
    for _, items in groupby(found, key=lambda item: item.source_id):
        facts = list(items)
        title = quoted(" ".join(facts[0].source_title.split())[:150])
        blocks.append(f"\n### A {facts[0].source_kind}: {title}")
        blocks += map(_describe_item, facts)
    return "\n".join(blocks)


def _describe_item(item: Evidence) -> str:
    whole = f"\n  The whole video: {quoted(item.whole_text)}" if item.whole_text else ""
    return f"[{item.number}] {quoted(item.text)}{whole}"
