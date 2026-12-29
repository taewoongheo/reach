"""A job queue in PostgreSQL.

A worker doesn't own a job, it leases it. While working it keeps extending the lease. If the
worker dies, the lease runs out and another worker takes the job.
"""

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.tables import JobRow, JobStatus

LEASE = timedelta(seconds=30)
MAX_ATTEMPTS = 3


def enqueue(session: AsyncSession, kind: str, payload: dict[str, Any]) -> JobRow:
    """Add a job to the caller's transaction.

    The caller commits, so the job and the change that needs it are saved together or not at all.
    """
    job = JobRow(id=uuid.uuid4(), kind=kind, payload=payload)
    session.add(job)
    return job


async def claim(session: AsyncSession, worker: str) -> JobRow | None:
    """Lease the oldest job that is waiting, or whose worker stopped extending its lease."""
    lease_ran_out = and_(JobRow.status == "running", JobRow.locked_until < func.now())
    job = await session.scalar(
        select(JobRow)
        .where(or_(JobRow.status == "queued", lease_ran_out))
        .order_by(JobRow.created_at)
        .limit(1)
        # Two workers must not get the same row, and one must not wait for the other's lock.
        .with_for_update(skip_locked=True)
    )
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    job.locked_by = worker
    job.locked_until = func.now() + LEASE
    await session.commit()
    await session.refresh(job)
    return job


async def extend_lease(session: AsyncSession, job_id: uuid.UUID, worker: str) -> bool:
    """Return False when the work must stop: someone cancelled it, or the lease was lost."""
    cancel_requested = await session.scalar(
        update(JobRow)
        .where(_held_by(job_id, worker))
        .values(locked_until=func.now() + LEASE)
        .returning(JobRow.cancel_requested)
    )
    await session.commit()
    return cancel_requested is False


async def cancel(session: AsyncSession, job_id: uuid.UUID) -> bool:
    """Cancel in the caller's transaction. Return False when a worker has to stop its work first."""
    cancelled = await session.scalar(
        update(JobRow)
        .where(JobRow.id == job_id, JobRow.status == "queued")
        .values(status="cancelled", finished_at=func.now())
        .returning(JobRow.id)
    )
    if cancelled:
        return True
    await session.execute(
        update(JobRow)
        .where(JobRow.id == job_id, JobRow.status == "running")
        .values(cancel_requested=True)
    )
    return False


async def finish(
    session: AsyncSession,
    job_id: uuid.UUID,
    worker: str,
    status: JobStatus,
    error: str | None = None,
) -> None:
    await session.execute(
        update(JobRow)
        .where(_held_by(job_id, worker))
        .values(status=status, error=error, finished_at=func.now(), locked_until=None)
    )
    await session.commit()


async def give_back(session: AsyncSession, job_id: uuid.UUID, worker: str) -> None:
    """Return an unfinished job when the worker shuts down, so the next one starts right away."""
    await session.execute(
        update(JobRow)
        .where(_held_by(job_id, worker))
        .values(status="queued", attempts=JobRow.attempts - 1, locked_by=None, locked_until=None)
    )
    await session.commit()


def _held_by(job_id: uuid.UUID, worker: str):
    # A worker that slept through its lease must not touch a job another worker has taken.
    return and_(JobRow.id == job_id, JobRow.locked_by == worker, JobRow.status == "running")
