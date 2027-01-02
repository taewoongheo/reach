import asyncio
from contextlib import suppress
from datetime import timedelta

from sqlalchemy import func, select, update

from app.db import SessionLocal
from app.engine.jobs import queue
from app.engine.jobs.worker import JobHandler, Worker
from app.tables import JobRow


async def add_job(session, kind="test", **payload) -> JobRow:
    job = queue.enqueue(session, kind, payload)
    await session.commit()
    return job


async def reload(session, job: JobRow) -> JobRow:
    await session.refresh(job)
    return job


async def let_lease_run_out(session, job: JobRow) -> None:
    await session.execute(
        update(JobRow).where(JobRow.id == job.id).values(locked_until=func.now() - queue.LEASE)
    )
    await session.commit()


async def test_a_job_is_saved_only_with_the_change_that_needs_it(session):
    queue.enqueue(session, "test", {})
    await session.rollback()
    assert await session.scalar(select(func.count()).select_from(JobRow)) == 0


async def test_two_workers_never_get_the_same_job(session):
    for number in range(5):
        await add_job(session, number=number)

    async def claim(worker: str):
        async with SessionLocal() as own_session:
            return await queue.claim(own_session, worker)

    claimed = await asyncio.gather(*(claim(f"worker-{n}") for n in range(8)))
    ids = [claim.job_id for claim in claimed if claim]
    assert len(ids) == len(set(ids)) == 5


async def test_a_job_whose_worker_died_goes_to_another(session):
    job = await add_job(session)
    assert await queue.claim(session, "first")
    assert await queue.claim(session, "second") is None

    await let_lease_run_out(session, job)
    taken = await queue.claim(session, "second")
    assert taken and taken.job_id == job.id
    assert taken.attempts == 2


async def test_a_lost_lease_gives_no_right_to_the_job(session):
    job = await add_job(session)
    # One worker does several jobs at once, so the same worker can be the one that takes it again.
    lost = await queue.claim(session, "worker")
    await let_lease_run_out(session, job)
    current = await queue.claim(session, "worker")
    assert lost and current

    assert await queue.extend_lease(session, lost) is False
    await queue.finish(session, lost, "done")
    assert (await reload(session, job)).status == "running"
    await queue.finish(session, current, "done")
    assert (await reload(session, job)).status == "done"


async def test_the_worker_runs_a_job_and_records_a_failure(session):
    seen, failures = [], []

    async def run(payload):
        seen.append(payload["number"])
        if payload["number"] == 2:
            raise ValueError("broken")

    async def on_failed(payload, reason):
        failures.append((payload["number"], reason))

    good, bad = await add_job(session, number=1), await add_job(session, number=2)
    worker = Worker({"test": JobHandler(run, on_failed=on_failed)})
    assert await worker.run_next() and await worker.run_next()
    assert await worker.run_next() is False

    assert seen == [1, 2]
    assert failures == [(2, "broken")]
    assert (await reload(session, good)).status == "done"
    assert (await reload(session, bad)).status == "failed"
    assert bad.error == "broken"


async def test_a_job_that_keeps_killing_workers_is_given_up(session):
    runs, failures = [], []

    async def run(payload):
        runs.append(payload)

    async def on_failed(payload, reason):
        failures.append(reason)

    job = await add_job(session)
    for _ in range(queue.MAX_ATTEMPTS):
        await queue.claim(session, "dead")
        await let_lease_run_out(session, job)
    await Worker({"test": JobHandler(run, on_failed=on_failed)}).run_next()

    assert (await reload(session, job)).status == "failed"
    assert (len(runs), len(failures)) == (0, 1)


async def test_cancelling_a_job_stops_its_work(session):
    started, cancelled = asyncio.Event(), []

    async def run(payload):
        started.set()
        await asyncio.sleep(30)

    async def on_cancelled(payload, reason):
        cancelled.append(reason)

    job = await add_job(session)
    worker = Worker({"test": JobHandler(run, on_cancelled=on_cancelled)}, heartbeat_seconds=0.05)
    working = asyncio.create_task(worker.run_next())
    await started.wait()
    await session.execute(update(JobRow).values(cancel_requested=True))
    await session.commit()
    await asyncio.wait_for(working, timeout=5)

    assert (await reload(session, job)).status == "cancelled"
    assert cancelled == ["cancelled"]


async def test_shutting_down_hands_the_job_back(session):
    started = asyncio.Event()

    async def run(payload):
        started.set()
        await asyncio.sleep(30)

    job = await add_job(session)
    working = asyncio.create_task(Worker({"test": JobHandler(run)}).run_next())
    await started.wait()
    working.cancel()
    await asyncio.gather(working, return_exceptions=True)

    assert (await reload(session, job)).status == "queued"
    assert job.attempts == 0


async def test_shutting_down_works_even_when_a_handler_ignores_it(session):
    started, runs = asyncio.Event(), []

    async def run(payload):
        runs.append(payload["number"])
        started.set()
        with suppress(asyncio.CancelledError):
            await asyncio.sleep(30)

    await add_job(session, number=1)
    await add_job(session, number=2)
    working = asyncio.create_task(Worker({"test": JobHandler(run)}, concurrency=1).run_forever())
    await started.wait()
    working.cancel()
    await asyncio.wait({working}, timeout=5)

    assert working.done()
    assert runs == [1]


async def test_work_stops_when_its_lease_cannot_be_extended(session, monkeypatch):
    stopped = asyncio.Event()

    async def run(payload):
        try:
            await asyncio.sleep(30)
        finally:
            stopped.set()

    async def broken(session, claim):
        raise ConnectionError("the database is gone")

    await add_job(session)
    monkeypatch.setattr(queue, "extend_lease", broken)
    monkeypatch.setattr(queue, "LEASE", timedelta(seconds=0.3))
    worker = Worker({"test": JobHandler(run)}, heartbeat_seconds=0.05)
    await asyncio.wait_for(worker.run_next(), timeout=5)
    assert stopped.is_set()
