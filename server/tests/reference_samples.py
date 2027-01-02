"""An account with one video that did far better than its others, and a study told in it."""

import math
import re
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from zlib import crc32

from sqlalchemy.ext.asyncio import AsyncSession

from app.planning.formats import store as formats
from app.planning.references.searching import embeddings
from app.tables import EMBEDDING_SIZE, CommentRow, FactRow, SourceRow

FIRST_DAY = datetime(2026, 1, 1, tzinfo=UTC)
MEASURED = datetime(2026, 6, 1, tzinfo=UTC)

FACTS = [
    "The study of triceps pushdowns had 16 men and lasted 6 weeks.",
    "In the study of triceps pushdowns, the arms were scanned with an MRI.",
    "One drop set of triceps pushdowns grew the triceps 10.4% and three normal sets 5.1%.",
]
HOOK = "One drop set grew the triceps twice as much as three full sets."
COMMENT = "I will just do three drop sets then"


async def pretend_to_embed(texts: Sequence[str]) -> list[list[float]]:
    """Texts that share words are close to each other, which is all the tests need."""
    return [_vector(text) for text in texts]


async def keep_the_order(question: str, texts: Sequence[str]) -> list[float]:
    """A reranker that agrees with the search before it."""
    return [-float(place) for place in range(len(texts))]


def _vector(text: str) -> list[float]:
    vector = [0.0] * EMBEDDING_SIZE
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        vector[crc32(word.encode()) % EMBEDDING_SIZE] += 1.0
    length = math.hypot(*vector) or 1.0
    return [number / length for number in vector]


async def add_account(
    session: AsyncSession, views: Sequence[int], *, account: str = "lifter", **values
) -> list[SourceRow]:
    """One video a day, with these views."""
    sources = [
        source(
            f"{account}/{day}",
            account=account,
            posted_at=FIRST_DAY + timedelta(days=day),
            views=count,
            **values,
        )
        for day, count in enumerate(views)
    ]
    session.add_all(sources)
    await session.flush()
    return sources


def source(name: str, **values) -> SourceRow:
    usual = {
        "kind": "video",
        "title": name,
        "text": "",
        "raw": {},
        "views": 100,
        "likes": 10,
        "saves": 0,
        "shares": 0,
        "measured_at": MEASURED,
    }
    return SourceRow(id=uuid.uuid4(), url=f"https://example.com/{name}", **(usual | values))


async def add_facts(session: AsyncSession, source: SourceRow, *texts: str) -> None:
    vectors = await embeddings.embed(texts)
    session.add_all(
        FactRow(source_id=source.id, text=text, embedding=vector)
        for text, vector in zip(texts, vectors, strict=True)
    )
    await session.flush()


async def fill_library(session: AsyncSession) -> SourceRow:
    """Everything a plan run needs. Returns the video that was a hit."""
    await formats.save_built_in(session)
    [format_id] = await formats.load_all(session)
    sources = await add_account(session, [100] * 11 + [1000])
    hit = sources[-1]
    hit.format_id = format_id
    hit.hook = HOOK
    [hit.hook_embedding, comment] = await embeddings.embed([HOOK, COMMENT])
    await add_facts(session, hit, *FACTS)
    session.add(
        CommentRow(source_id=hit.id, external_id="1", text=COMMENT, likes=3, embedding=comment)
    )
    await session.commit()
    return hit
