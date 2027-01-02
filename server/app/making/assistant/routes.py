from collections.abc import AsyncIterable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.sse import EventSourceResponse

from app.db import SessionDep
from app.engine.llm.client import LLMClient, get_llm
from app.making.assistant.service import AssistantEvent, AssistantRequest, answer
from app.making.video.routes import VideoDep
from app.making.video.store import Video

router = APIRouter(tags=["assistant"])


async def seen_video(video: VideoDep, body: AssistantRequest, session: SessionDep) -> Video:
    # Checked before the stream begins. After that the status code is already sent.
    if video.version != body.version:
        raise HTTPException(status_code=409, detail="영상이 바뀌었습니다. 최신 편집본을 불러오세요")
    # The session stays open until the stream ends. Closed now, it doesn't hold a connection.
    await session.close()
    return video


@router.post("/videos/{id}/assistant", response_class=EventSourceResponse)
async def ask_assistant(
    body: AssistantRequest,
    video: Annotated[Video, Depends(seen_video)],
    llm: Annotated[LLMClient, Depends(get_llm)],
) -> AsyncIterable[AssistantEvent]:
    async for event in answer(llm, video, body):
        yield event
