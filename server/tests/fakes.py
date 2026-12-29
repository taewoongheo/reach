import asyncio
from collections.abc import Callable
from typing import Any

from app.llm.client import LLMClient
from app.llm.model import Completion, Usage

Answer = dict[str, Any] | Exception | Callable[[], Any]


class ScriptedModel:
    """Gives the listed answers in order, raises the exceptions, and keeps what it was asked."""

    def __init__(self, *answers: Answer) -> None:
        self.answers = list(answers)
        self.prompts: list[str] = []

    async def complete(self, **request) -> Completion:
        self.prompts.append(request["prompt"])
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Completion(output=answer, usage=Usage(input_tokens=10, output_tokens=5))


class StuckModel:
    """Never answers, like a call that is still running when something happens to the worker."""

    def __init__(self) -> None:
        self.called = asyncio.Event()

    async def complete(self, **request) -> Completion:
        self.called.set()
        await asyncio.Event().wait()


def client(model) -> LLMClient:
    return LLMClient(model, backoff_seconds=0)
