import asyncio
import logging
import os
import socket
import uuid
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from dataclasses import dataclass
from typing import Any

from app.db import SessionLocal
from app.engine.jobs import queue
from app.engine.jobs.queue import Claim
from app.tables import JobStatus

logger = logging.getLogger(__name__)

Payload = dict[str, Any]


async def _ignore(payload: Payload, reason: str) -> None:
    pass


@dataclass(frozen=True)
class JobHandler:
    run: Callable[[Payload], Coroutine[Any, Any, None]]
    # Called when the job ends without `run` finishing, so the feature can show what happened.
    on_failed: Callable[[Payload, str], Awaitable[None]] = _ignore
    on_cancelled: Callable[[Payload, str], Awaitable[None]] = _ignore


class Worker:
    def __init__(
        self,
        handlers: Mapping[str, JobHandler],
        *,
        concurrency: int = 3,
        poll_seconds: float = 0.5,
        # Also how long cancelling takes, because the worker notices it when it extends the lease.
        heartbeat_seconds: float = 2,
    ) -> None:
        self.name = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"
        self._handlers = handlers
        self._concurrency = concurrency
        self._poll_seconds = poll_seconds
        self._heartbeat_seconds = heartbeat_seconds

    async def run_forever(self) -> None:
        async with asyncio.TaskGroup() as group:
            for _ in range(self._concurrency):
                group.create_task(self._loop())

    async def run_next(self) -> bool:
        """Do one job. Return False when there was nothing to do."""
        async with SessionLocal() as session:
            claim = await queue.claim(session, self.name)
        if claim is None:
            return False
        await self._work(claim)
        return True

    async def _loop(self) -> None:
        # Shutting down cancels this task, but the running handler may swallow that. So ask.
        while not _is_shutting_down():
            try:
                worked = await self.run_next()
            except Exception:
                # The database may be restarting. One bad moment must not end the worker.
                logger.exception("could not take a job")
                worked = False
            if not worked:
                await asyncio.sleep(self._poll_seconds)

    async def _work(self, claim: Claim) -> None:
        handler = self._handlers.get(claim.kind)
        if handler is None:
            await self._finish(claim, "failed", f"unknown job kind: {claim.kind}")
            return
        if claim.cancel_requested:
            # Cancelled while its last worker was dying.
            await self._end(claim, handler.on_cancelled, "cancelled", "cancelled")
            return
        if claim.attempts > queue.MAX_ATTEMPTS:
            # Every worker that tried this job died. Trying again would kill the next one.
            reason = f"the worker stopped {queue.MAX_ATTEMPTS} times while doing this"
            await self._end(claim, handler.on_failed, "failed", reason)
            return

        task = asyncio.create_task(handler.run(claim.payload))
        heartbeat = asyncio.create_task(self._keep_lease(claim, task))
        try:
            await task
        except asyncio.CancelledError:
            await self._after_cancel(claim, handler)
            if _is_shutting_down():
                raise
        except Exception as error:
            logger.exception("job %s (%s) failed", claim.job_id, claim.kind)
            await self._end(claim, handler.on_failed, "failed", str(error))
        else:
            await self._finish(claim, "done")
        finally:
            heartbeat.cancel()

    async def _keep_lease(self, claim: Claim, task: asyncio.Task[None]) -> None:
        """Extend the lease again and again. Stop the work when that is no longer possible."""
        now = asyncio.get_running_loop().time
        lease_ends = now() + queue.LEASE.total_seconds()
        keep_going = True
        while keep_going:
            await asyncio.sleep(self._heartbeat_seconds)
            asked_at = now()
            try:
                async with asyncio.timeout_at(lease_ends), SessionLocal() as session:
                    keep_going = await queue.extend_lease(session, claim)
                lease_ends = asked_at + queue.LEASE.total_seconds()
            except Exception:
                logger.exception("could not extend the lease of job %s", claim.job_id)
                # Try again while the lease lasts. After that another worker may do this job.
                keep_going = now() < lease_ends
        task.cancel()

    async def _after_cancel(self, claim: Claim, handler: JobHandler) -> None:
        async with SessionLocal() as session:
            job = await queue.find_held(session, claim)
            if job is None:
                return
            if not job.cancel_requested:
                await queue.give_back(session, claim)
                return
        await self._end(claim, handler.on_cancelled, "cancelled", "cancelled")

    async def _end(
        self,
        claim: Claim,
        tell_feature: Callable[[Payload, str], Awaitable[None]],
        status: JobStatus,
        reason: str,
    ) -> None:
        async with SessionLocal() as session:
            if await queue.find_held(session, claim) is None:
                return  # another worker has the job now, and will tell how it ends
        # The feature first: if this worker dies in between, the job is taken again and nothing
        # is left showing "running" forever.
        await tell_feature(claim.payload, reason)
        await self._finish(claim, status, reason)

    async def _finish(self, claim: Claim, status: JobStatus, error: str | None = None) -> None:
        async with SessionLocal() as session:
            await queue.finish(session, claim, status, error)


def _is_shutting_down() -> bool:
    """Whether the worker itself was told to stop, and not only the job it is doing."""
    task = asyncio.current_task()
    return task is not None and task.cancelling() > 0
