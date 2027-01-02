"""A job queue in PostgreSQL.

A worker doesn't own a job, it leases it. While working it keeps extending the lease. If the
worker dies, the lease runs out and another worker takes the job.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.tables import JobRow, JobStatus

LEASE = timedelta(seconds=30)
MAX_ATTEMPTS = 3


@dataclass(frozen=True)
class Claim:
    """One hold on a job. Taking the same job again, even by the same worker, is another claim."""

    job_id: uuid.UUID
    holder: str
    kind: str
    payload: dict[str, Any]
    attempts: int
    cancel_requested: bool


def enqueue(
    session: AsyncSession, kind: str, payload: dict[str, Any], *, id: uuid.UUID | None = None
) -> JobRow:
    """Add a job to the caller's transaction.

    The caller commits, so the job and the change that needs it are saved together or not at all.
    """
    job = JobRow(id=id or uuid.uuid4(), kind=kind, payload=payload)
    session.add(job)
    return job


async def claim(session: AsyncSession, worker: str) -> Claim | None:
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
    # A worker does several jobs at once, so its name alone doesn't tell two claims apart.
    job.locked_by = holder = f"{worker}:{uuid.uuid4().hex}"
    job.locked_until = func.now() + LEASE
    await session.commit()
    return Claim(
        job_id=job.id,
        holder=holder,
        kind=job.kind,
        payload=job.payload,
        attempts=job.attempts,
        cancel_requested=job.cancel_requested,
    )


async def extend_lease(session: AsyncSession, claim: Claim) -> bool:
    """Return False when the work must stop: someone cancelled it, or the lease was lost."""
    cancel_requested = await session.scalar(
        update(JobRow)
        .where(_held(claim))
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


async def find_held(session: AsyncSession, claim: Claim) -> JobRow | None:
    """Return the job, or None when it was lost to another claim."""
    return await session.scalar(select(JobRow).where(_held(claim)))


async def finish(
    session: AsyncSession, claim: Claim, status: JobStatus, error: str | None = None
) -> None:
    await session.execute(
        update(JobRow)
        .where(_held(claim))
        .values(status=status, error=error, finished_at=func.now(), locked_until=None)
    )
    await session.commit()


async def give_back(session: AsyncSession, claim: Claim) -> None:
    """Return an unfinished job when the worker shuts down, so the next one starts right away."""
    await session.execute(
        update(JobRow)
        .where(_held(claim))
        .values(status="queued", attempts=JobRow.attempts - 1, locked_by=None, locked_until=None)
    )
    await session.commit()


def _held(claim: Claim):
    # A worker that slept through its lease must not touch a job that was claimed again. When
    # nobody has claimed it yet, the work is still valid, so the time doesn't matter here.
    return and_(
        JobRow.id == claim.job_id, JobRow.locked_by == claim.holder, JobRow.status == "running"
    )
