"""Keep a row about every call to a language model: what was asked, what came back, what it cost."""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from app.common.cancellation import finish_despite_cancel
from app.db import SessionLocal
from app.engine.llm.model import LLMError, Usage
from app.tables import LLMCallRow


@dataclass
class Outcome:
    """The caller fills this in as soon as it knows more."""

    output: dict[str, Any] | None = None
    usage: Usage = field(default_factory=Usage)


@asynccontextmanager
async def recorded(
    *, purpose: str, model: str, system: str, prompt: str, step_id: uuid.UUID | None = None
) -> AsyncIterator[Outcome]:
    """Save the call when the block ends, however it ends."""
    started = time.monotonic()
    outcome = Outcome()
    failure: str | None = None
    try:
        yield outcome
    except LLMError as error:
        failure, outcome.usage = str(error), error.usage
        raise
    except asyncio.CancelledError:
        failure = "cancelled"
        raise
    except Exception as error:
        failure = repr(error)
        raise
    finally:
        row = LLMCallRow(
            step_id=step_id,
            purpose=purpose,
            model=model,
            system=storable(system),
            prompt=storable(prompt),
            output=storable(outcome.output),
            error=storable(failure),
            input_tokens=outcome.usage.input_tokens,
            cached_tokens=outcome.usage.cached_tokens,
            output_tokens=outcome.usage.output_tokens,
            cost_usd=outcome.usage.cost_usd,
            duration_ms=round((time.monotonic() - started) * 1000),
        )
        await finish_despite_cancel(_save(row))


async def _save(row: LLMCallRow) -> None:
    async with SessionLocal() as session:
        session.add(row)
        await session.commit()


def storable(value: Any) -> Any:
    """Replace U+0000, which a model can write and PostgreSQL can't store."""
    match value:
        case str():
            return value.replace("\0", "\N{REPLACEMENT CHARACTER}")
        case list():
            return [storable(item) for item in value]
        case dict():
            return {storable(key): storable(item) for key, item in value.items()}
    return value
