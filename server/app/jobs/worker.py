import asyncio
import logging
import os
import socket
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select

from app.db import SessionLocal
from app.jobs import queue
from app.tables import JobRow

logger = logging.getLogger(__name__)

Payload = dict[str, Any]


async def _ignore(payload: Payload, reason: str) -> None:
    pass


@dataclass(frozen=True)
class JobHandler:
    run: Callable[[Payload], Awaitable[None]]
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
            job = await queue.claim(session, self.name)
        if job is None:
            return False
        await self._work(job)
        return True

    async def _loop(self) -> None:
        while True:
            try:
                worked = await self.run_next()
            except Exception:
                # The database may be restarting. One bad moment must not end the worker.
                logger.exception("could not take a job")
                worked = False
            if not worked:
                await asyncio.sleep(self._poll_seconds)

    async def _work(self, job: JobRow) -> None:
        handler = self._handlers.get(job.kind)
        if handler is None:
            await self._finish(job, "failed", f"unknown job kind: {job.kind}")
            return
        if job.cancel_requested:
            # Cancelled while its last worker was dying.
            await handler.on_cancelled(job.payload, "cancelled")
            await self._finish(job, "cancelled")
            return
        if job.attempts > queue.MAX_ATTEMPTS:
            # Every worker that tried this job died. Trying again would kill the next one.
            reason = f"the worker stopped {queue.MAX_ATTEMPTS} times while doing this"
            await handler.on_failed(job.payload, reason)
            await self._finish(job, "failed", reason)
            return

        task = asyncio.create_task(handler.run(job.payload))
        heartbeat = asyncio.create_task(self._keep_lease(job, task))
        try:
            await task
        except asyncio.CancelledError:
            await self._after_cancel(job, handler)
            if asyncio.current_task().cancelling():
                raise  # the worker itself is shutting down
        except Exception as error:
            logger.exception("job %s (%s) failed", job.id, job.kind)
            await handler.on_failed(job.payload, str(error))
            await self._finish(job, "failed", str(error))
        else:
            await self._finish(job, "done")
        finally:
            heartbeat.cancel()

    async def _keep_lease(self, job: JobRow, task: asyncio.Task[None]) -> None:
        while True:
            await asyncio.sleep(self._heartbeat_seconds)
            try:
                async with SessionLocal() as session:
                    keep_going = await queue.extend_lease(session, job.id, self.name)
            except Exception:
                logger.exception("could not extend the lease of job %s", job.id)
                continue
            if not keep_going:
                task.cancel()
                return

    async def _after_cancel(self, job: JobRow, handler: JobHandler) -> None:
        async with SessionLocal() as session:
            current = await session.scalar(select(JobRow).where(JobRow.id == job.id))
            if current is None or current.locked_by != self.name:
                return  # the lease was lost, so the job belongs to another worker now
            if not current.cancel_requested:
                await queue.give_back(session, job.id, self.name)
                return
        await handler.on_cancelled(job.payload, "cancelled")
        await self._finish(job, "cancelled")

    async def _finish(self, job: JobRow, status: str, error: str | None = None) -> None:
        async with SessionLocal() as session:
            await queue.finish(session, job.id, self.name, status, error)
