"""The process that does the long work: `python -m app.worker`."""

import asyncio
import logging
import signal

from app.jobs.worker import JobHandler, Worker

HANDLERS: dict[str, JobHandler] = {}


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    worker = asyncio.create_task(Worker(HANDLERS).run_forever())
    # Cancelling lets each running job be handed back before the process ends.
    loop = asyncio.get_running_loop()
    for number in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(number, worker.cancel)
    try:
        await worker
    except asyncio.CancelledError:
        logging.info("worker stopped")


if __name__ == "__main__":
    asyncio.run(main())
