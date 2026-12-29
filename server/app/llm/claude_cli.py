"""Claude through the `claude` command, which uses the subscription this machine is logged in to."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from app.llm.model import Completion, LLMError, Usage
from app.process import ProcessTimeout, run_process

# 408 timeout, 409 conflict, 429 rate limit, 5xx server trouble.
RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}


class ClaudeCLI:
    def __init__(self, command: str = "claude", timeout: float = 300) -> None:
        self._command = command
        self._timeout = timeout

    async def complete(
        self, *, model: str, system: str, prompt: str, json_schema: dict[str, Any]
    ) -> Completion:
        command = [
            self._command,
            "--print",
            *("--output-format", "json"),
            *("--model", model),
            *("--system-prompt", system),
            *("--json-schema", json.dumps(json_schema)),
            *("--tools", ""),
            *isolated(),
        ]
        # The prompt goes through stdin: a command line has a length limit and shows up in `ps`.
        # An empty folder, so the CLI finds no project instructions to add.
        with tempfile.TemporaryDirectory() as empty:
            try:
                completed = await run_process(
                    command,
                    stdin=prompt,
                    timeout=self._timeout,
                    cwd=Path(empty),
                    env=subscription_env(),
                )
            except ProcessTimeout as error:
                raise LLMError(str(error), retryable=True) from error
        return parse_result(completed.stdout, completed.stderr)


def isolated() -> list[str]:
    """Keep this machine's own Claude Code setup (settings, instructions, MCP) out of the call."""
    return ["--setting-sources", "", "--strict-mcp-config", "--no-session-persistence"]


def subscription_env() -> dict[str, str]:
    """The CLI prefers an API key over the subscription, and an API key is billed per call."""
    return {name: value for name, value in os.environ.items() if name != "ANTHROPIC_API_KEY"}


def parse_result(stdout: str, stderr: str) -> Completion:
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError as error:
        raise LLMError(
            f"claude gave no JSON result: {stderr.strip()[-500:]}", retryable=False
        ) from error

    usage = parse_usage(result)
    if result.get("is_error"):
        status = result.get("api_error_status")
        raise LLMError(
            result.get("result") or f"claude failed ({status})",
            retryable=status in RETRYABLE_STATUS,
            usage=usage,
        )
    output = result.get("structured_output")
    if not isinstance(output, dict):
        raise LLMError("claude did not answer in the requested format", retryable=True, usage=usage)
    return Completion(output=output, usage=usage)


def parse_usage(result: dict[str, Any]) -> Usage:
    usage = result.get("usage", {})
    return Usage(
        input_tokens=usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0),
        cached_tokens=usage.get("cache_read_input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        cost_usd=result.get("total_cost_usd", 0.0),
    )
