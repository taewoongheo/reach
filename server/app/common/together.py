import asyncio
from collections.abc import Coroutine, Iterable
from typing import Any


async def together[T](work: Iterable[Coroutine[Any, Any, T]], *, at_once: int) -> list[T]:
    """Do all of it, a few at the same time, and return the results in order.

    When one fails, the others are stopped: nobody would use what they still find out.
    """
    gate = asyncio.Semaphore(at_once)

    async def wait_for_turn(one: Coroutine[Any, Any, T]) -> T:
        async with gate:
            return await one

    started = list(work)
    tasks = [asyncio.create_task(wait_for_turn(one)) for one in started]
    try:
        return await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for one in started:
            # Those that never had their turn. Python would warn about each of them.
            one.close()
