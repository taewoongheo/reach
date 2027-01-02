"""Meta's Muse models, which draw the scenes. https://dev.meta.ai/docs"""

import asyncio
import base64
import mimetypes
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

import httpx

from app.config import settings
from app.making.production.provider import TIMEOUT, ProviderError, call

Ratio = Literal["1:1", "3:4"]

# The largest that the longer side of a phone screen can show without scaling up.
IMAGE_SIZES: dict[Ratio, str] = {"1:1": "1600x1600", "3:4": "1440x1920"}
VIDEO_RESOLUTION = "720p"
MIN_VIDEO_SECONDS, MAX_VIDEO_SECONDS = 4, 30

# December 2026, https://dev.meta.ai/docs/pricing-rate-limits
IMAGE_USD = 0.01
VIDEO_USD_PER_SECOND = 0.08

VIDEO_DEADLINE_SECONDS = 20 * 60


class VideoFailed(ProviderError):
    """The service took the order but could not make the video. That order is over."""


class Muse:
    def __init__(self, client: httpx.AsyncClient, *, poll_seconds: float = 15) -> None:
        self._client = client
        self._poll_seconds = poll_seconds

    async def make_image(self, prompt: str, references: Sequence[Path], ratio: Ratio) -> bytes:
        """Draw one picture as PNG. The prompt calls the references @Image1, @Image2 and so on."""
        response = await call(
            self._client,
            "POST",
            "images/edits",
            json={
                "model": settings.muse_image_model,
                "prompt": prompt,
                "images": [{"image_url": data_url(path)} for path in references],
                "size": IMAGE_SIZES[ratio],
                "output_format": "png",
            },
        )
        return base64.b64decode(response.json()["data"][0]["b64_json"])

    async def order_video(
        self, prompt: str, references: Sequence[Path], ratio: Ratio, seconds: int
    ) -> str:
        """Order a video and return the id of the order. Making it takes minutes."""
        response = await call(
            self._client,
            "POST",
            "videos",
            json={
                "model": settings.muse_video_model,
                "prompt": prompt,
                "reference_images": [{"image_url": data_url(path)} for path in references],
                "ratio": ratio,
                "duration": seconds,
                "resolution": VIDEO_RESOLUTION,
            },
        )
        return response.json()["id"]

    async def collect_video(self, order_id: str) -> bytes:
        """Wait until an order is done, and download the mp4."""
        async with asyncio.timeout(VIDEO_DEADLINE_SECONDS):
            while True:
                order = (await call(self._client, "GET", f"videos/{order_id}")).json()
                if order["status"] == "completed":
                    break
                if order["status"] == "failed":
                    reason = (order.get("error") or {}).get("message", "이유를 알 수 없습니다")
                    raise VideoFailed(f"영상을 만들지 못했습니다: {reason}")
                await asyncio.sleep(self._poll_seconds)
        file = await call(self._client, "GET", f"videos/{order_id}/content", follow_redirects=True)
        return file.content


def open_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        # The slash at the end matters: without it, "v1" would be replaced and not extended.
        base_url=f"{settings.muse_url}/",
        headers={"Authorization": f"Bearer {settings.muse_api_key.get_secret_value()}"},
        timeout=TIMEOUT,
    )


def data_url(path: Path) -> str:
    """The picture itself, written as text, so it can travel inside JSON."""
    # The files this app made have no extension. They are the PNGs that `make_image` asks for.
    content_type = mimetypes.guess_type(path.name)[0] or "image/png"
    return f"data:{content_type};base64,{base64.b64encode(path.read_bytes()).decode()}"
