import asyncio
from collections.abc import Coroutine, Iterable
from typing import Any


async def together[T](work: Iterable[Coroutine[Any, Any, T]], *, at_once: int) -> list[T]:
    """Do all of it, a few at the same time, and return the results in order."""
    gate = asyncio.Semaphore(at_once)

    async def wait_for_turn(one: Coroutine[Any, Any, T]) -> T:
        async with gate:
            return await one

    return await asyncio.gather(*(wait_for_turn(one) for one in work))
