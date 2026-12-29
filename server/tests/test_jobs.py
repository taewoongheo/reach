import asyncio

from sqlalchemy import func, select, update

from app.db import SessionLocal
from app.jobs import queue
from app.jobs.worker import JobHandler, Worker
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
    ids = [job.id for job in claimed if job]
    assert len(ids) == len(set(ids)) == 5


async def test_a_job_whose_worker_died_goes_to_another(session):
    job = await add_job(session)
    assert await queue.claim(session, "first")
    assert await queue.claim(session, "second") is None

    await let_lease_run_out(session, job)
    taken = await queue.claim(session, "second")
    assert taken.id == job.id
    assert taken.attempts == 2


async def test_a_worker_that_lost_its_lease_cannot_finish_the_job(session):
    job = await add_job(session)
    await queue.claim(session, "first")
    await let_lease_run_out(session, job)
    await queue.claim(session, "second")

    assert await queue.extend_lease(session, job.id, "first") is False
    await queue.finish(session, job.id, "first", "done")
    assert (await reload(session, job)).status == "running"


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
    failures = []

    async def run(payload):
        raise AssertionError("must not run again")

    async def on_failed(payload, reason):
        failures.append(reason)

    job = await add_job(session)
    for _ in range(queue.MAX_ATTEMPTS):
        await queue.claim(session, "dead")
        await let_lease_run_out(session, job)
    await Worker({"test": JobHandler(run, on_failed=on_failed)}).run_next()

    assert (await reload(session, job)).status == "failed"
    assert len(failures) == 1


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
