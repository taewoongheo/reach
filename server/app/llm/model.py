"""What the rest of the app knows about a language model. How it is reached is hidden here."""

from dataclasses import dataclass
from typing import Any, Protocol


class LLMError(Exception):
    """A call that gave no usable answer.

    `retryable` says whether the same call may work a moment later (overloaded, timed out,
    malformed answer) or not (unknown model, not logged in).
    """

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


@dataclass(frozen=True)
class Completion:
    output: dict[str, Any]
    usage: Usage


class LanguageModel(Protocol):
    async def complete(
        self, *, model: str, system: str, prompt: str, json_schema: dict[str, Any]
    ) -> Completion:
        """Answer `prompt` with a JSON object that follows `json_schema`."""
        ...
