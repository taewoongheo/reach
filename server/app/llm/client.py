"""The one place the app calls a language model from."""

import asyncio
import time
import uuid
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.cancellation import finish_despite_cancel
from app.config import settings
from app.db import SessionLocal
from app.llm.claude_cli import ClaudeCLI
from app.llm.model import LanguageModel, LLMError, Usage
from app.tables import LLMCallRow

Answer = TypeVar("Answer", bound=BaseModel)


class LLMClient:
    """Adds what every call needs: a validated answer, retries, and a record."""

    def __init__(
        self,
        language_model: LanguageModel,
        *,
        max_attempts: int = 3,
        backoff_seconds: float = 2,
    ) -> None:
        self._language_model = language_model
        self._max_attempts = max_attempts
        self._backoff_seconds = backoff_seconds

    async def ask(
        self,
        answer_type: type[Answer],
        *,
        purpose: str,
        model: str,
        system: str,
        prompt: str,
        step_id: uuid.UUID | None = None,
    ) -> Answer:
        for attempt in range(1, self._max_attempts + 1):
            try:
                return await self._ask_once(
                    answer_type,
                    purpose=purpose,
                    model=model,
                    system=system,
                    prompt=prompt,
                    step_id=step_id,
                )
            except LLMError as error:
                if not error.retryable or attempt == self._max_attempts:
                    raise
                # Wait longer each time: 2, 4, 8 seconds.
                await asyncio.sleep(self._backoff_seconds * 2 ** (attempt - 1))
        raise AssertionError("unreachable")

    async def _ask_once(
        self,
        answer_type: type[Answer],
        *,
        purpose: str,
        model: str,
        system: str,
        prompt: str,
        step_id: uuid.UUID | None,
    ) -> Answer:
        started = time.monotonic()
        output: dict[str, Any] | None = None
        usage = Usage()
        failure: str | None = None
        try:
            completion = await self._language_model.complete(
                model=model,
                system=system,
                prompt=prompt,
                json_schema=answer_type.model_json_schema(),
            )
            output, usage = storable(completion.output), completion.usage
            return answer_type.model_validate(output)
        except ValidationError as error:
            failure = f"the answer broke its own schema: {error}"
            raise LLMError(failure, retryable=True) from error
        except LLMError as error:
            failure, usage = str(error), error.usage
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
                system=system,
                prompt=prompt,
                output=output,
                error=storable(failure),
                input_tokens=usage.input_tokens,
                cached_tokens=usage.cached_tokens,
                output_tokens=usage.output_tokens,
                cost_usd=usage.cost_usd,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
            await finish_despite_cancel(_record(row))


async def _record(row: LLMCallRow) -> None:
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


llm = LLMClient(ClaudeCLI(settings.claude_command))
