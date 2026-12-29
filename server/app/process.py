"""Run another program without blocking the event loop, and never leave it behind."""

import asyncio
import os
import signal
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

GRACE_SECONDS = 3
# One line of output can hold a whole JSON answer, far more than asyncio's 64 KiB default.
LINE_LIMIT = 32 * 1024 * 1024


class ProcessTimeout(Exception):
    pass


@dataclass(frozen=True)
class Completed:
    exit_code: int
    stdout: str
    stderr: str


async def run_process(
    command: Sequence[str],
    *,
    timeout: float,
    stdin: str = "",
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    on_line: Callable[[str], None] | None = None,
) -> Completed:
    """Run `command` to the end. `on_line` sees each line of stdout as soon as it is printed."""
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=cwd,
        env=env,
        limit=LINE_LIMIT,
        # A group of its own, so the programs it starts (Chrome, for the renderer) die with it.
        start_new_session=True,
    )
    try:
        async with asyncio.timeout(timeout):
            # Read both outputs while writing the input: a full pipe would stop the program.
            stdout, stderr, _ = await asyncio.gather(
                _read_lines(process.stdout, on_line),
                process.stderr.read(),
                _write(process.stdin, stdin),
            )
            exit_code = await process.wait()
    except TimeoutError as error:
        raise ProcessTimeout(f"{command[0]} did not finish in {timeout:.0f} seconds") from error
    finally:
        # Reached on success, on a timeout, and when the caller is cancelled.
        if process.returncode is None:
            await _stop(process)
    return Completed(exit_code, stdout, stderr.decode(errors="replace"))


async def _read_lines(stream: asyncio.StreamReader, on_line: Callable[[str], None] | None) -> str:
    lines = []
    async for raw in stream:
        line = raw.decode(errors="replace")
        lines.append(line)
        if on_line:
            on_line(line.rstrip("\n"))
    return "".join(lines)


async def _write(stream: asyncio.StreamWriter, text: str) -> None:
    # The program may exit without reading its input. Its exit code tells why.
    with suppress(BrokenPipeError, ConnectionResetError):
        stream.write(text.encode())
        await stream.drain()
        stream.close()


async def _stop(process: asyncio.subprocess.Process) -> None:
    _signal_group(process, signal.SIGTERM)
    try:
        async with asyncio.timeout(GRACE_SECONDS):
            await process.wait()
    except TimeoutError:
        _signal_group(process, signal.SIGKILL)
        await process.wait()


def _signal_group(process: asyncio.subprocess.Process, number: signal.Signals) -> None:
    with suppress(ProcessLookupError):
        os.killpg(process.pid, number)
