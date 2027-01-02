"""Google's Gemini, which reads the script aloud. Muse has no voices.

https://aistudio.google.com/docs/speech-generation
"""

import base64

import httpx

from app.config import settings
from app.making.production.provider import TIMEOUT, ProviderError, call

# The first published episode was read this way, and all episodes should sound alike.
STYLE = (
    "Calm, confident coach explaining something simple. Steady, slightly fast pace, short pauses"
    " between sentences. No hype."
)


async def read_aloud(client: httpx.AsyncClient, script: str) -> bytes:
    """Return the voice as WAV."""
    response = await call(
        client,
        "POST",
        "interactions",
        json={
            "model": settings.voice_model,
            "input": [
                {
                    "type": "user_input",
                    "content": [
                        {
                            "type": "text",
                            "text": script,
                            "annotations": [{"type": "speech_metadata", "style": STYLE}],
                        }
                    ],
                }
            ],
            "response_format": {"type": "audio"},
            "generation_config": {
                "speech_config": [{"voice": await find_voice(client, settings.voice_name)}]
            },
        },
    )
    sounds = [
        content["data"]
        for step in response.json().get("steps", [])
        if step["type"] == "model_output"
        for content in step["content"]
        if content["type"] == "audio"
    ]
    if not sounds:
        raise ProviderError("Gemini가 음성 없이 답했습니다")
    return base64.b64decode(sounds[-1])


async def find_voice(client: httpx.AsyncClient, name: str) -> str:
    """The id of a voice from the library, or the name itself for one of the built-in voices."""
    response = await call(client, "GET", "voices", params={"search": name})
    for voice in response.json().get("voices", []):
        if voice.get("display_name", "").lower() == name.lower():
            return voice["id"]
    return name


def open_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=f"{settings.gemini_url}/",
        headers={"x-goog-api-key": settings.gemini_api_key.get_secret_value()},
        timeout=TIMEOUT,
    )
