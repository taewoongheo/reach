import json

import pytest
from pydantic import BaseModel, field_validator
from sqlalchemy import select

from app.llm.claude_cli import ClaudeCLI, parse_result
from app.llm.client import LLMClient
from app.llm.model import Completion, LLMError, Usage
from app.tables import LLMCallRow


class Line(BaseModel):
    text: str

    @field_validator("text")
    @classmethod
    def not_empty(cls, value: str) -> str:
        if not value:
            raise ValueError("empty")
        return value


class ScriptedModel:
    """Answers with the given outputs in order. An exception in the list is raised instead."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers)

    async def complete(self, **request) -> Completion:
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Completion(output=answer, usage=Usage(input_tokens=10, output_tokens=5))


async def ask(model: ScriptedModel) -> Line:
    client = LLMClient(model, backoff_seconds=0)
    return await client.ask(Line, purpose="test", model="any", system="s", prompt="p")


async def test_records_every_attempt(session):
    model = ScriptedModel(LLMError("overloaded", retryable=True), {"text": ""}, {"text": "hi"})
    assert (await ask(model)).text == "hi"

    calls = (await session.scalars(select(LLMCallRow).order_by(LLMCallRow.created_at))).all()
    assert [call.error is None for call in calls] == [False, False, True]
    assert calls[2].output == {"text": "hi"}
    assert calls[2].input_tokens == 10


async def test_records_what_a_failed_call_cost_and_why_it_failed(session):
    spent = Usage(input_tokens=10, output_tokens=5, cost_usd=0.1)
    with pytest.raises(LLMError):
        await ask(ScriptedModel(LLMError("bad request", retryable=False, usage=spent)))
    with pytest.raises(FileNotFoundError):
        await ask(ScriptedModel(FileNotFoundError("claude")))

    calls = (await session.scalars(select(LLMCallRow).order_by(LLMCallRow.created_at))).all()
    assert (calls[0].output_tokens, calls[0].cost_usd) == (5, 0.1)
    assert "claude" in calls[1].error


async def test_an_answer_postgres_cannot_store_is_cleaned(session):
    assert (await ask(ScriptedModel({"text": "a\0b"}))).text == "a\N{REPLACEMENT CHARACTER}b"


async def test_does_not_repeat_a_call_that_cannot_work(session):
    model = ScriptedModel(LLMError("not logged in", retryable=False), {"text": "hi"})
    with pytest.raises(LLMError, match="not logged in"):
        await ask(model)
    assert len(model.answers) == 1


async def test_gives_up_after_three_attempts(session):
    model = ScriptedModel(*[LLMError("overloaded", retryable=True)] * 4)
    with pytest.raises(LLMError):
        await ask(model)
    assert len(model.answers) == 1


async def test_cli_sends_the_prompt_through_stdin_and_hides_the_api_key(tmp_path, monkeypatch):
    # A stand-in for the claude command that answers with what it received.
    command = tmp_path / "claude"
    command.write_text(
        """#!/usr/bin/env python3
import json, os, sys
key = os.environ.get("ANTHROPIC_API_KEY")
answer = {"stdin": sys.stdin.read(), "args": sys.argv[1:], "key": key}
print(json.dumps({"structured_output": answer, "usage": {"cache_creation_input_tokens": 7,
    "input_tokens": 2, "cache_read_input_tokens": 3, "output_tokens": 4}, "total_cost_usd": 0.01}))
"""
    )
    command.chmod(0o755)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")

    completion = await ClaudeCLI(str(command)).complete(
        model="sonnet", system="be brief", prompt="hello", json_schema={"type": "object"}
    )
    assert completion.output["stdin"] == "hello"
    assert "hello" not in completion.output["args"]
    assert completion.output["key"] is None
    assert completion.usage == Usage(
        input_tokens=9, cached_tokens=3, output_tokens=4, cost_usd=0.01
    )


@pytest.mark.parametrize(("status", "retryable"), [(429, True), (529, True), (404, False)])
def test_cli_errors_say_whether_to_retry(status, retryable):
    stdout = json.dumps({"is_error": True, "api_error_status": status, "result": "sorry"})
    with pytest.raises(LLMError, match="sorry") as caught:
        parse_result(stdout, "")
    assert caught.value.retryable is retryable
