"""The prompts of the plan loop. Each is a file in this folder."""

import json
from collections.abc import Iterable
from pathlib import Path

from app.engine.llm.prompts import load_prompt

FOLDER = Path(__file__).parent


def prompt(name: str, **values: str) -> str:
    return load_prompt(FOLDER / f"{name}.md", **values)


def quoted(text: str) -> str:
    """As JSON on one line, so that a collected text can't pass for a part of the prompt."""
    return json.dumps(text, ensure_ascii=False)


def numbered(texts: Iterable[str]) -> str:
    return "\n".join(f"{number}. {text}" for number, text in enumerate(texts, start=1))
