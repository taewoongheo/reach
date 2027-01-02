import asyncio
import base64
import json
from collections.abc import Callable
from typing import Any

import httpx

from app.engine.llm.client import LLMClient
from app.engine.llm.model import Completion, Usage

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
    """A call that is still running when something happens.

    It ends when the test gives an answer.
    """

    def __init__(self) -> None:
        self.called = asyncio.Event()
        self._answer: asyncio.Future[Completion] = asyncio.get_running_loop().create_future()

    def answer(self, output: dict[str, Any]) -> None:
        self._answer.set_result(Completion(output=output, usage=Usage()))

    async def complete(self, **request) -> Completion:
        self.called.set()
        return await self._answer


def client(model) -> LLMClient:
    return LLMClient(model, backoff_seconds=0)


class PretendMuse:
    """Answers like the service, and remembers the orders by the action they ask for."""

    def __init__(self, drawings: dict[str, bytes]) -> None:
        self.drawings = drawings
        self.images: list[dict] = []
        self.videos: list[dict] = []
        self.refused: set[str] = set()
        self.failed_videos: set[str] = set()
        self.stuck = False

    def answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/v1/")
        if request.method == "POST":
            order = json.loads(request.content)
            if any(f"The {slot} pose." in order["prompt"] for slot in self.refused):
                error = {"message": "not allowed", "code": "content_policy_violation"}
                return httpx.Response(400, json={"error": error})
            if path == "images/edits":
                self.images.append(order)
                picture = base64.b64encode(self.drawings["image"]).decode()
                return httpx.Response(200, json={"data": [{"b64_json": picture}]})
            self.videos.append(order)
            return httpx.Response(200, json={"id": f"video-{len(self.videos)}", "status": "queued"})
        if path.endswith("/content"):
            return httpx.Response(200, content=self.drawings["video"])
        order_id = path.split("/")[1]
        if self.stuck:
            return httpx.Response(200, json={"id": order_id, "status": "in_progress"})
        if order_id in self.failed_videos:
            error = {"message": "too busy", "retryable": True}
            return httpx.Response(200, json={"id": order_id, "status": "failed", "error": error})
        return httpx.Response(200, json={"id": order_id, "status": "completed"})


def pretend_client(answer) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url="https://service.test/v1/", transport=httpx.MockTransport(answer)
    )


async def pretend_to_render(document, output, on_progress) -> None:
    output.write_bytes(b"mp4")
