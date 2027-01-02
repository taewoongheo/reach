import asyncio
import sys
import time

import pytest

from app.common.process import ProcessTimeout, run_process


async def test_returns_output_and_exit_code():
    script = "import sys; print(sys.stdin.read().upper()); print('oops', file=sys.stderr); exit(3)"
    completed = await run_process([sys.executable, "-c", script], stdin="hello", timeout=10)
    assert completed.stdout == "HELLO\n"
    assert completed.stderr == "oops\n"
    assert completed.exit_code == 3


async def test_reports_each_line_while_the_program_still_runs():
    seen = []
    script = "import time; print('first', flush=True); time.sleep(0.3); print('second')"
    started = time.monotonic()
    await run_process(
        [sys.executable, "-c", script],
        timeout=10,
        on_line=lambda line: seen.append((line, time.monotonic() - started)),
    )
    assert [line for line, _ in seen] == ["first", "second"]
    assert seen[1][1] - seen[0][1] > 0.2


async def test_timeout_also_stops_the_programs_it_started(tmp_path):
    # The child would create the file one second from now, if it outlived its parent.
    survived = tmp_path / "survived"
    script = f"sleep 1 && touch {survived} & sleep 30"
    with pytest.raises(ProcessTimeout):
        await run_process(["sh", "-c", script], timeout=0.3)
    await asyncio.sleep(1.2)
    assert not survived.exists()


async def test_cancelling_stops_the_program(tmp_path):
    finished = tmp_path / "finished"
    task = asyncio.create_task(run_process(["sh", "-c", f"sleep 1; touch {finished}"], timeout=10))
    await asyncio.sleep(0.2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.sleep(1.2)
    assert not finished.exists()


async def test_a_program_left_behind_by_a_finished_one_is_stopped(tmp_path):
    survived = tmp_path / "survived"
    # It gives up its outputs, so nothing but its process group connects it to us.
    script = f"(sleep 1; touch {survived}) >/dev/null 2>&1 & exit 0"
    completed = await run_process(["sh", "-c", script], timeout=10)
    assert completed.exit_code == 0
    await asyncio.sleep(1.2)
    assert not survived.exists()


async def test_cancelling_twice_still_stops_a_program_that_ignores_the_first_signal(
    tmp_path, monkeypatch
):
    monkeypatch.setattr("app.common.process.GRACE_SECONDS", 0.5)
    survived = tmp_path / "survived"
    script = f"trap '' TERM; sleep 2; touch {survived}"
    task = asyncio.create_task(run_process(["sh", "-c", script], timeout=10))
    await asyncio.sleep(0.2)
    task.cancel()
    await asyncio.sleep(0.1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.sleep(2)
    assert not survived.exists()
