"""Reads each source once: which format it has, how it begins, and what it says."""

import json
import logging
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import delete, exists, func, select

from app.common.together import together
from app.config import settings
from app.db import SessionLocal
from app.engine.llm.client import LLMClient
from app.engine.llm.model import LLMError
from app.engine.llm.prompts import load_prompt
from app.planning.formats import store as formats
from app.planning.formats.schema import Format
from app.planning.references.searching import embeddings
from app.tables import FactRow, SourceRow

PROMPT = Path(__file__).parent / "prompts" / "read.md"
# How many sources are read at the same time. Each one is a program of its own.
READERS = 10
# A caption with only a few words and tags has nothing to take out.
SHORTEST_TEXT = 60

log = logging.getLogger(__name__)


class Reading(BaseModel):
    format: str | None
    hook: str | None
    facts: list[str]


async def read_all(llm: LLMClient, *, empty: bool = False) -> None:
    """Read every source that wasn't read yet. One that fails is left for the next time.

    With `empty`, also read those again that gave no facts. Most of them are not about training.
    """
    length = func.length(SourceRow.title) + func.length(SourceRow.text)
    wanted = SourceRow.read_at.is_(None)
    if empty:
        wanted |= ~exists().where(FactRow.source_id == SourceRow.id)
    async with SessionLocal() as session:
        known = await formats.load_all(session)
        query = select(SourceRow).where(wanted, length >= SHORTEST_TEXT)
        # The most watched first, and papers last, in case the reading is stopped halfway.
        most_watched = SourceRow.views.desc().nulls_last()
        waiting = list(await session.scalars(query.order_by(most_watched)))

    async def read(source: SourceRow) -> None:
        try:
            await save(source.id, await read_source(llm, source, known), known)
        except LLMError as error:
            log.warning("could not read %s: %s", source.url, error)

    await together(map(read, waiting), at_once=READERS)


async def read_source(
    llm: LLMClient, source: SourceRow, known: Mapping[uuid.UUID, Format]
) -> Reading:
    return await llm.ask(
        Reading,
        purpose="read_source",
        model=settings.reader_model,
        system=load_prompt(PROMPT, formats="\n\n".join(map(describe, known.values()))),
        prompt=json.dumps(
            {"kind": source.kind, "title_or_caption": source.title, "text": source.text},
            ensure_ascii=False,
            indent=2,
        ),
    )


async def save(source_id: uuid.UUID, reading: Reading, known: Mapping[uuid.UUID, Format]) -> None:
    """Keep what was read. What an earlier reading of the same source gave is replaced."""
    hook = (reading.hook or "").strip()
    facts = list(dict.fromkeys(fact.strip() for fact in reading.facts if fact.strip()))
    vectors = await embeddings.embed([*facts, *([hook] if hook else [])])
    async with SessionLocal() as session:
        source = await session.get_one(SourceRow, source_id)
        ids = {format.name: id for id, format in known.items()}
        if source.kind != "paper":
            source.format_id = ids.get(reading.format or "")
        if hook:
            source.hook, source.hook_embedding = hook, vectors.pop()
        await session.execute(delete(FactRow).where(FactRow.source_id == source_id))
        session.add_all(
            FactRow(source_id=source_id, text=fact, embedding=vector)
            for fact, vector in zip(facts, vectors, strict=True)
        )
        source.read_at = datetime.now(UTC)
        await session.commit()


def describe(format: Format) -> str:
    parts = ", ".join(slot.name for slot in format.slots)
    return f'"{format.name}": {format.topic_shape} Its parts in order: {parts}.'
