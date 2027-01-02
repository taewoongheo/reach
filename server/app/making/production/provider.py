"""HTTP calls to services that cost money."""

import asyncio
import random

import httpx

MAX_ATTEMPTS = 4
# The service says that the request failed. Failed requests are not billed, so it can be sent again.
NOT_DONE = {429, 500, 502, 503, 504}
MAX_WAIT_SECONDS = 60

# Pictures are made while the request waits, so the answer can take minutes.
TIMEOUT = httpx.Timeout(300, connect=15)


class ProviderError(Exception):
    """The service refused the request or could not do it. The message is shown to the user."""


async def call(
    client: httpx.AsyncClient, method: str, url: str, *, first_wait: float = 2, **request
) -> httpx.Response:
    """Send a request, and try again when that can't cost anything twice.

    When the connection breaks while waiting for an answer, the service may have done the work. Only
    a GET is sent again then, because it orders nothing.
    """
    problem = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = await client.request(method, url, **request)
        except httpx.HTTPError as error:
            problem = f"{client.base_url.host}의 답을 받지 못했습니다 ({type(error).__name__})"
            never_sent = isinstance(error, httpx.ConnectError | httpx.ConnectTimeout)
            if not never_sent and method != "GET":
                raise ProviderError(problem) from error
            asked_wait = None
        else:
            if response.is_success:
                return response
            problem = describe(response)
            if response.status_code not in NOT_DONE:
                raise ProviderError(problem)
            asked_wait = response.headers.get("retry-after")
        if attempt < MAX_ATTEMPTS:
            await asyncio.sleep(wait_seconds(attempt, first_wait, asked_wait))
    raise ProviderError(problem)


def wait_seconds(attempt: int, first_wait: float, asked: str | None) -> float:
    """What the service asks for, or longer after each attempt: about 2, 4 and 8 seconds.

    The random part keeps several scenes that failed together from coming back together.
    """
    if asked and asked.isdigit():
        return min(int(asked), MAX_WAIT_SECONDS)
    return first_wait * 2 ** (attempt - 1) * random.uniform(1, 1.5)


def describe(response: httpx.Response) -> str:
    """The reason the service gives. Both services put it at error.message."""
    try:
        reason = response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        reason = response.text[:300] or response.reason_phrase
    return f"{response.request.url.host} {response.status_code}: {reason}"
