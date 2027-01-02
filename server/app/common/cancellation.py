import asyncio
from collections.abc import Coroutine


async def finish_despite_cancel(work: Coroutine) -> None:
    """Run `work` to its end even when the caller is cancelled, and only then pass that on.

    For cleaning up: an `await` in a `finally` block can be cancelled like any other.
    """
    task = asyncio.create_task(work)
    cancelled: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as error:
            cancelled = error
        except Exception:
            break  # the work failed, and `result` below raises that
    if cancelled:
        raise cancelled
    task.result()
