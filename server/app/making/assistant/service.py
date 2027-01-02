"""One request to the assistant, from the user's words to a saved change."""

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncGenerator
from contextlib import suppress
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.config import settings
from app.db import SessionLocal
from app.engine.llm.client import LLMClient
from app.engine.llm.model import AgentEvent, LLMError, ToolServer
from app.engine.llm.prompts import load_prompt
from app.making.assistant.drafts import Draft, open_draft
from app.making.assistant.tools import outline
from app.making.video import store
from app.making.video.store import Video

logger = logging.getLogger(__name__)

PROMPTS = Path(__file__).parent / "prompts"


class Message(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=10_000)


class AssistantRequest(BaseModel):
    # The version the user sees. The assistant must not work on another one.
    version: int
    message: str = Field(min_length=1, max_length=4_000)
    # The server keeps no conversation, so the browser sends what was said before.
    history: list[Message] = Field(default=[], max_length=20)
    frame: int = Field(default=0, ge=0)
    # What the user pointed at. Without any, the request is about the whole video.
    layer_ids: list[uuid.UUID] = Field(default=[], max_length=200)


class Finished(BaseModel):
    type: Literal["finished"] = "finished"
    changed: bool


class Failed(BaseModel):
    type: Literal["failed"] = "failed"
    message: str


AssistantEvent = AgentEvent | Finished | Failed


async def answer(
    llm: LLMClient, video: Video, request: AssistantRequest
) -> AsyncGenerator[AssistantEvent, None]:
    """Report what the assistant says and does while it works, and save its changes at the end."""
    events: asyncio.Queue[AgentEvent | None] = asyncio.Queue()
    with open_draft(video) as draft:
        work = asyncio.create_task(
            llm.work(
                purpose="edit_video",
                model=settings.assistant_model,
                system=load_prompt(PROMPTS / "system.md"),
                prompt=write_prompt(video, request),
                tools=ToolServer("video", f"{settings.api_url}/mcp/", draft.token),
                on_event=events.put_nowait,
            )
        )
        work.add_done_callback(lambda _: events.put_nowait(None))
        try:
            while (event := await events.get()) is not None:
                yield event
            await work
            await save(draft)
            yield Finished(changed=draft.is_changed)
        except LLMError as error:
            yield Failed(message=str(error))
        except store.UnknownFile:
            yield Failed(
                message="없는 파일을 넣으려고 해서 저장하지 않았습니다. 다시 요청해 주세요"
            )
        except store.VersionConflict:
            yield Failed(message="그사이 영상이 바뀌어서 저장하지 못했습니다")
        except Exception:
            logger.exception("the assistant failed")
            yield Failed(message="예상하지 못한 오류로 멈췄습니다. 서버 기록을 확인하세요")
        finally:
            # Still running only when the user pressed stop or closed the page.
            work.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await work


async def save(draft: Draft) -> None:
    if not draft.is_changed:
        return
    async with SessionLocal() as session:
        await store.save(session, draft.video.id, draft.video.version, draft.document)
        await session.commit()


def write_prompt(video: Video, request: AssistantRequest) -> str:
    document = video.document
    facts = {
        "width": document.width,
        "height": document.height,
        "fps": document.fps,
        "duration": document.duration,
        "background_color": document.background_color,
    }
    targets = [
        f"- {layer.name} ({layer.id})" for layer in document.layers if layer.id in request.layer_ids
    ]
    conversation = [message.model_dump() for message in request.history]
    return load_prompt(
        PROMPTS / "request.md",
        video=as_json(facts),
        layers="\n".join(as_json(layer) for layer in outline(document)),
        conversation="\n".join(as_json(message) for message in conversation) or "없음",
        frame=str(request.frame),
        targets="\n".join(targets) or "없음",
        message=request.message,
    )


def as_json(value: object) -> str:
    # JSON marks where every text ends, so words inside the video can't pass for our own.
    return json.dumps(value, ensure_ascii=False)
