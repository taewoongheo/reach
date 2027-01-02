"""Claude through the `claude` command, which uses the subscription this machine is logged in to."""

import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.common.process import Completed, ProcessTimeout, run_process
from app.engine.llm.model import (
    AgentEvent,
    Completion,
    FinishedWork,
    LLMError,
    TextWritten,
    ToolServer,
    ToolUsed,
    Usage,
)

# 408 timeout, 409 conflict, 429 rate limit, 5xx server trouble.
RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}


class ClaudeCLI:
    def __init__(self, command: str = "claude", timeout: float = 300) -> None:
        self._command = command
        self._timeout = timeout

    async def complete(
        self, *, model: str, system: str, prompt: str, json_schema: dict[str, Any]
    ) -> Completion:
        with tempfile.TemporaryDirectory() as folder:
            completed = await self._run(
                *("--output-format", "json"),
                *("--json-schema", json.dumps(json_schema)),
                model=model,
                system=system,
                prompt=prompt,
                folder=Path(folder),
            )
        result = parse_result(completed.stdout, completed.stderr)
        return Completion(output=read_answer(result), usage=parse_usage(result))

    async def work(
        self,
        *,
        model: str,
        system: str,
        prompt: str,
        tools: ToolServer,
        on_event: Callable[[AgentEvent], None],
    ) -> FinishedWork:
        stream = EventStream(on_event)
        with tempfile.TemporaryDirectory() as folder:
            # A file only this user can read. On the command line, `ps` would show the token.
            config = Path(folder, "tools.json")
            config.write_text(json.dumps(mcp_config(tools)))
            completed = await self._run(
                *("--output-format", "stream-json", "--verbose", "--include-partial-messages"),
                *("--mcp-config", str(config)),
                # Every tool that is not on this list is refused, because nobody is there to ask.
                *("--allowedTools", f"mcp__{tools.name}", "--permission-mode", "dontAsk"),
                model=model,
                system=system,
                prompt=prompt,
                folder=Path(folder),
                on_line=stream.read_line,
            )
        result = parse_result(stream.result, completed.stderr)
        return FinishedWork(text=result.get("result", ""), usage=parse_usage(result))

    async def _run(
        self,
        *options: str,
        model: str,
        system: str,
        prompt: str,
        folder: Path,
        on_line: Callable[[str], None] | None = None,
    ) -> Completed:
        command = [
            self._command,
            "--print",
            *("--model", model),
            *("--system-prompt", system),
            # No built-in tools: the model must not read or change files on this machine.
            *("--tools", ""),
            # Keep this machine's own Claude Code setup (settings, MCP servers) out of the call.
            *("--setting-sources", "", "--strict-mcp-config", "--no-session-persistence"),
            *options,
        ]
        try:
            # The prompt goes through stdin: a command line has a length limit and shows up in
            # `ps`. The folder is new, so the CLI finds no project instructions in it.
            return await run_process(
                command,
                stdin=prompt,
                timeout=self._timeout,
                cwd=folder,
                env=subscription_env(),
                on_line=on_line,
            )
        except ProcessTimeout as error:
            raise LLMError(str(error), retryable=True) from error


class EventStream:
    """Reads the JSON lines that the CLI prints while it works."""

    def __init__(self, on_event: Callable[[AgentEvent], None]) -> None:
        self._on_event = on_event
        self._has_text = False
        self.result = ""

    def read_line(self, line: str) -> None:
        if not line.startswith("{"):
            return
        match json.loads(line):
            case {"type": "result"}:
                self.result = line
            case {"type": "stream_event", "event": event}:
                self._read_piece(event)
            case {"type": "assistant", "message": {"content": blocks}}:
                for block in blocks:
                    if block["type"] == "tool_use":
                        # The CLI calls our tools mcp__<server>__<tool>.
                        self._on_event(ToolUsed(name=block["name"].split("__")[-1]))

    def _read_piece(self, event: dict[str, Any]) -> None:
        match event:
            case {"type": "content_block_start", "content_block": {"type": "text"}}:
                # What it says after using a tool is a new paragraph.
                if self._has_text:
                    self._on_event(TextWritten(text="\n\n"))
            case {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}:
                self._has_text = True
                self._on_event(TextWritten(text=text))


def mcp_config(tools: ToolServer) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {tools.token}"}
    return {"mcpServers": {tools.name: {"type": "http", "url": tools.url, "headers": headers}}}


def subscription_env() -> dict[str, str]:
    """The CLI prefers an API key over the subscription, and an API key is billed per call."""
    return {name: value for name, value in os.environ.items() if name != "ANTHROPIC_API_KEY"}


def parse_result(stdout: str, stderr: str) -> dict[str, Any]:
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError as error:
        raise LLMError(
            f"claude gave no JSON result: {stderr.strip()[-500:]}", retryable=False
        ) from error
    if result.get("is_error"):
        status = result.get("api_error_status")
        raise LLMError(
            result.get("result") or f"claude failed ({status})",
            retryable=status in RETRYABLE_STATUS,
            usage=parse_usage(result),
        )
    return result


def read_answer(result: dict[str, Any]) -> dict[str, Any]:
    output = result.get("structured_output")
    if not isinstance(output, dict):
        raise LLMError(
            "claude did not answer in the requested format",
            retryable=True,
            usage=parse_usage(result),
        )
    return output


def parse_usage(result: dict[str, Any]) -> Usage:
    usage = result.get("usage", {})
    return Usage(
        input_tokens=usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0),
        cached_tokens=usage.get("cache_read_input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        cost_usd=result.get("total_cost_usd", 0.0),
    )
