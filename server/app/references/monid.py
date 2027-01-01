"""Monid, a paid service that reads public pages of TikTok. Every answer is kept on disk."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.config import settings
from app.process import ProcessTimeout, run_process

# A long answer isn't printed, but put here for a while.
ANSWERS_HOST = "sfs.monid.ai"


class MonidError(Exception):
    pass


@dataclass(frozen=True)
class Answer:
    output: dict[str, Any]
    # Views and likes keep growing, so a number means little without its date.
    measured_at: datetime


async def ask(
    provider: str, endpoint: str, query: dict[str, Any], *, fresh: bool = False
) -> Answer:
    """Call an endpoint, or read what it said last time. With `fresh` it is paid for again."""
    kept = _file_of(provider, endpoint, query)
    if kept.exists() and not fresh:
        answer = json.loads(kept.read_text())
    else:
        answer = await _call(provider, endpoint, query)
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(json.dumps(answer))
    return Answer(answer["output"], datetime.fromisoformat(answer["createdAt"]))


def _file_of(provider: str, endpoint: str, query: dict[str, Any]) -> Path:
    request = json.dumps([provider, endpoint, query], sort_keys=True)
    name = hashlib.md5(request.encode(), usedforsecurity=False).hexdigest()[:14]
    return settings.collected_dir / f"{name}.json"


async def _call(provider: str, endpoint: str, query: dict[str, Any]) -> dict[str, Any]:
    command = [
        *(settings.monid_command, "run", "--provider", provider, "--endpoint", endpoint),
        *("--wait", "90", "--json", "--query", json.dumps(query)),
    ]
    try:
        completed = await run_process(command, timeout=120)
    except ProcessTimeout as error:
        raise MonidError(str(error)) from error
    # The command may print a notice before the JSON.
    _, brace, rest = completed.stdout.partition("{")
    try:
        answer = json.loads(brace + rest)
    except json.JSONDecodeError as error:
        reason = (completed.stderr or completed.stdout).strip()[-300:]
        raise MonidError(f"{endpoint}: {reason}") from error
    output = answer.get("output")
    if not output:
        raise MonidError(f"{endpoint}: {json.dumps(answer)[:300]}")
    if link := _download_link(output):
        answer["output"] = await _download(link)
    return answer


def _download_link(output: dict[str, Any]) -> str | None:
    data = output.get("data")
    return data.get("download_link") if isinstance(data, dict) else None


async def _download(link: str) -> dict[str, Any]:
    if urlsplit(link).hostname != ANSWERS_HOST:
        raise MonidError(f"the answer is at an unexpected address: {link}")
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.get(link)
        response.raise_for_status()
        return response.json()
