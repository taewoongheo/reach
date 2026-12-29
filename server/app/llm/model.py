"""What the rest of the app knows about a language model. How it is reached is hidden here."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class LLMError(Exception):
    """A call that gave no usable answer.

    `retryable` says whether the same call may work a moment later (overloaded, timed out,
    malformed answer) or not (unknown model, not logged in). A failed call can still cost tokens.
    """

    def __init__(self, message: str, *, retryable: bool, usage: Usage | None = None) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.usage = usage or Usage()


@dataclass(frozen=True)
class Completion:
    output: dict[str, Any]
    usage: Usage


@dataclass(frozen=True)
class ToolServer:
    """Where the model finds its tools (over MCP), and the token that says what it may touch."""

    name: str
    url: str
    token: str


class TextWritten(BaseModel):
    type: Literal["text"] = "text"
    text: str


class ToolUsed(BaseModel):
    type: Literal["tool"] = "tool"
    name: str


AgentEvent = TextWritten | ToolUsed


@dataclass(frozen=True)
class FinishedWork:
    text: str
    usage: Usage


class LanguageModel(Protocol):
    async def complete(
        self, *, model: str, system: str, prompt: str, json_schema: dict[str, Any]
    ) -> Completion:
        """Answer `prompt` with a JSON object that follows `json_schema`."""
        ...

    async def work(
        self,
        *,
        model: str,
        system: str,
        prompt: str,
        tools: ToolServer,
        on_event: Callable[[AgentEvent], None],
    ) -> FinishedWork:
        """Use `tools` as often as needed, and report every piece of text and every tool."""
        ...
