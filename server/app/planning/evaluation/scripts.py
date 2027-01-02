"""Measures whether our scripts are as good as those of the account the format was taken from.

A model gets one script of that account and one of ours, without knowing which is which. At 50% it
can only guess. Far above that, it still finds something that gives ours away.
"""

import random
import re
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.common.together import together
from app.config import settings
from app.db import SessionLocal
from app.engine.llm.client import LLMClient
from app.engine.llm.prompts import load_prompt
from app.planning.references.collecting.accounts import EXAMPLE
from app.tables import RunRow, RunStepRow, SourceRow

PROMPTS = Path(__file__).parent / "prompts"
# How many scripts of the account the model may read before it has to tell one from ours.
EXAMPLES = 6
SYSTEM = (
    "You judge scripts of short gym videos. Punctuation and capitals were removed from all of "
    "them, so ignore that."
)


class Choice(BaseModel):
    # The reason comes first, so that the choice follows from it.
    reason: str
    better: Literal["A", "B"]


class Verdict(BaseModel):
    """How often the script of the account was chosen, and what was said when it was."""

    share: float
    reasons: list[str]


async def measure(llm: LLMClient, *, count: int) -> dict[str, Verdict]:
    """Compare our newest scripts, at most `count`, with random ones of the account."""
    async with SessionLocal() as session:
        ours = await _our_scripts(session, count)
        theirs = await _their_scripts(session)
    if not ours or len(theirs) <= EXAMPLES:
        raise ValueError(f"{len(ours)} scripts of ours and {len(theirs)} of {EXAMPLE} are too few")
    random.shuffle(theirs)
    examples, others = theirs[:EXAMPLES], theirs[EXAMPLES:]
    shown = "\n\n".join(f"Example {n}: {text}" for n, text in enumerate(examples, start=1))

    async def tell_apart(first: str, second: str) -> Choice:
        return await _ask(
            llm, load_prompt(PROMPTS / "tell_apart.md", examples=shown, first=first, second=second)
        )

    async def prefer(first: str, second: str) -> Choice:
        return await _ask(llm, load_prompt(PROMPTS / "prefer.md", first=first, second=second))

    pairs = [(random.choice(others), script) for script in ours]
    return {
        "told apart": await _judge(tell_apart, pairs),
        "preferred": await _judge(prefer, pairs),
    }


async def _judge(
    ask: Callable[[str, str], Awaitable[Choice]], pairs: list[tuple[str, str]]
) -> Verdict:
    async def chooses_theirs(theirs: str, ours: str) -> str | None:
        # Models like the first of two a little more, so neither side may always be the first.
        if random.random() < 0.5:
            choice, place = await ask(theirs, ours), "A"
        else:
            choice, place = await ask(ours, theirs), "B"
        return choice.reason if choice.better == place else None

    results = await together([chooses_theirs(*pair) for pair in pairs], at_once=8)
    reasons = [reason for reason in results if reason is not None]
    return Verdict(share=len(reasons) / len(pairs), reasons=reasons)


async def _ask(llm: LLMClient, request: str) -> Choice:
    return await llm.ask(
        Choice,
        purpose="compare_scripts",
        model=settings.judge_model,
        system=SYSTEM,
        prompt=request,
    )


async def _our_scripts(session: AsyncSession, count: int) -> list[str]:
    runs = await session.scalars(
        select(RunRow)
        .where(RunRow.settings.is_not(None))
        .options(selectinload(RunRow.steps))
        .order_by(RunRow.created_at.desc())
    )
    scripts = [script for run in runs if (script := _newest_shown(run.steps))]
    return [plain(" ".join(line["text"] for line in script)) for script in scripts[:count]]


def _newest_shown(steps: Iterable[RunStepRow]) -> list[dict[str, Any]] | None:
    """The last script of a run that passed its check. The others were never shown to anyone."""
    written = shown = None
    for step in steps:
        if step.status != "succeeded" or step.output is None:
            continue
        if step.name == "write_script":
            written = step.output["script"]
        elif step.name == "check_script" and step.output["problem"] is None:
            shown = written
    return shown


async def _their_scripts(session: AsyncSession) -> list[str]:
    texts = await session.scalars(
        select(SourceRow.text).where(
            SourceRow.account == EXAMPLE, SourceRow.format_id.is_not(None), SourceRow.text != ""
        )
    )
    return [plain(text) for text in texts]


def plain(script: str) -> str:
    """As speech recognition writes it. Otherwise the commas would show which script is ours."""
    words = script.lower().replace("%", " percent").replace("-", " ")
    return " ".join(re.sub(r"[^a-z0-9.' ]|\.(?!\d)", " ", words).split())
