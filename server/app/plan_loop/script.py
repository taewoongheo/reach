"""Writes the script from the evidence, and checks what code can check."""

import re
import uuid
from collections.abc import Iterable, Iterator, Mapping, Sequence
from itertools import groupby
from typing import Literal

from pydantic import BaseModel, create_model

from app.config import settings
from app.formats.schema import Format, Search, Slot
from app.llm.client import LLMClient
from app.plan_loop.prompts import prompt
from app.plan_loop.state import Evidence, Line, Problem

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
HANGUL = re.compile("[\u3131-\u318e\uac00-\ud7a3]")
# How far a number in the script may be from the one in its source.
ROUNDING = 0.5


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
        *_lines_in_korean(written.values()),
        *_facts_without_evidence(format, written, evidence),
        *_mixed_sources(format, written, evidence),
    ]
    return Problem(can_be_fixed=True, message="\n".join(mistakes)) if mistakes else None


def _lines_in_korean(lines: Iterable[Line]) -> Iterator[str]:
    for line in lines:
        if HANGUL.search(line.text):
            yield f"{line.slot} is in Korean. The whole script has to be in English."


def _facts_without_evidence(
    format: Format, written: Mapping[str, Line], evidence: Sequence[Evidence]
) -> Iterator[str]:
    """A fact needs evidence, and its numbers must be in what the source says."""
    sources = {item.number: item.source_id for item in evidence}
    for slot in format.slots:
        line = written.get(slot.name)
        if line is None or not slot.is_fact:
            continue
        used = {sources[number] for number in line.evidence if number in sources}
        if not used:
            yield f"{slot.name} states a fact but names no evidence."
            continue
        known = _numbers_in(" ".join(item.text for item in evidence if item.source_id in used))
        for number in _numbers_in(line.text):
            # "Plus 10" is fine for 9.6 or 10.4.
            if all(abs(number - other) > ROUNDING for other in known):
                yield f"{slot.name} says {number:g}, but its source does not have that number."


def _mixed_sources(
    format: Format, written: Mapping[str, Line], evidence: Sequence[Evidence]
) -> Iterator[str]:
    sources = {item.number: item.source_id for item in evidence}
    for search in format.searches:
        lines = [written[name] for name in search.slots if name in written]
        used = {sources[number] for line in lines for number in line.evidence if number in sources}
        if search.one_source and len(used) > 1:
            yield f"{', '.join(search.slots)} must all come from one and the same source."


def _numbers_in(text: str) -> list[float]:
    return [float(number.replace(",", "")) for number in NUMBER.findall(text)]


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
        title = " ".join(facts[0].source_title.split())[:150]
        blocks.append(f"\n### A {facts[0].source_kind}: {title}")
        blocks += map(_describe_item, facts)
    return "\n".join(blocks)


def _describe_item(item: Evidence) -> str:
    whole = f"\n  The whole video: {item.whole_text}" if item.whole_text else ""
    return f"[{item.number}] {item.text}{whole}"
