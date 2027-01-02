"""The one place the app calls a language model from."""

import asyncio
import uuid
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.config import settings
from app.engine.llm.claude_cli import ClaudeCLI
from app.engine.llm.model import AgentEvent, LanguageModel, LLMError, ToolServer
from app.engine.llm.record import recorded, storable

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
        call = {"purpose": purpose, "model": model, "system": system, "prompt": prompt}
        async with recorded(**call, step_id=step_id) as outcome:
            completion = await self._language_model.complete(
                model=model,
                system=system,
                prompt=prompt,
                json_schema=answer_type.model_json_schema(),
            )
            outcome.output, outcome.usage = storable(completion.output), completion.usage
            try:
                return answer_type.model_validate(outcome.output)
            except ValidationError as error:
                reason = f"the answer broke its own schema: {error}"
                raise LLMError(reason, retryable=True, usage=completion.usage) from error

    async def work(
        self,
        *,
        purpose: str,
        model: str,
        system: str,
        prompt: str,
        tools: ToolServer,
        on_event: Callable[[AgentEvent], None],
    ) -> str:
        """Let the model use tools until it is done, and return what it said.

        This is never retried: the tools may already have changed something.
        """
        call = {"purpose": purpose, "model": model, "system": system, "prompt": prompt}
        async with recorded(**call) as outcome:
            finished = await self._language_model.work(
                model=model, system=system, prompt=prompt, tools=tools, on_event=on_event
            )
            outcome.output, outcome.usage = {"text": finished.text}, finished.usage
            return finished.text


llm = LLMClient(ClaudeCLI(settings.claude_command))


def get_llm() -> LLMClient:
    """For FastAPI's Depends, so a test can put another model in its place."""
    return llm
