"""The one place the app calls a language model from."""

import asyncio
import time
import uuid
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.config import settings
from app.db import SessionLocal
from app.llm.claude_cli import ClaudeCLI
from app.llm.model import Completion, LanguageModel, LLMError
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
        completion: Completion | None = None
        failure: str | None = None
        try:
            completion = await self._language_model.complete(
                model=model,
                system=system,
                prompt=prompt,
                json_schema=answer_type.model_json_schema(),
            )
            return answer_type.model_validate(completion.output)
        except ValidationError as error:
            failure = f"the answer broke its own schema: {error}"
            raise LLMError(failure, retryable=True) from error
        except LLMError as error:
            failure = str(error)
            raise
        except asyncio.CancelledError:
            failure = "cancelled"
            raise
        finally:
            usage = completion.usage if completion else None
            row = LLMCallRow(
                step_id=step_id,
                purpose=purpose,
                model=model,
                system=system,
                prompt=prompt,
                output=completion.output if completion else None,
                error=failure,
                input_tokens=usage.input_tokens if usage else 0,
                cached_tokens=usage.cached_tokens if usage else 0,
                output_tokens=usage.output_tokens if usage else 0,
                cost_usd=usage.cost_usd if usage else 0.0,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
            async with SessionLocal() as session:
                session.add(row)
                await session.commit()


llm = LLMClient(ClaudeCLI(settings.claude_command))
