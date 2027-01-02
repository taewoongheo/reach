import asyncio

import pytest

from app.common.together import together


async def test_results_come_in_order():
    async def after(seconds: float) -> float:
        await asyncio.sleep(seconds)
        return seconds

    assert await together(map(after, [0.02, 0, 0.01]), at_once=2) == [0.02, 0, 0.01]


async def test_the_others_stop_when_one_fails():
    begun: list[int] = []
    stopped: list[int] = []

    async def work(number: int) -> None:
        begun.append(number)
        if number == 1:
            raise ValueError("no answer")
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            stopped.append(number)
            raise

    with pytest.raises(ValueError, match="no answer"):
        await together(map(work, range(5)), at_once=2)
    # Number 0 was running, and may be followed by one that got the place of number 1.
    assert 0 in stopped
    assert set(begun) - {1} == set(stopped)
