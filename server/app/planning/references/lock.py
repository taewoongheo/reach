"""Keeps a command from running twice at the same time, also in two terminals."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from zlib import crc32

from sqlalchemy import func, select

from app.db import engine


class AlreadyRunning(Exception):
    pass


@asynccontextmanager
async def only_one(command: str) -> AsyncIterator[None]:
    """PostgreSQL gives the lock back when the connection ends, so a crash can't leave it behind."""
    key = crc32(command.encode())
    async with engine.connect() as connection:
        if not await connection.scalar(select(func.pg_try_advisory_lock(key))):
            raise AlreadyRunning(f"'{command}' is already running")
        # The lock belongs to the connection, so no transaction has to stay open for it.
        await connection.commit()
        try:
            yield
        finally:
            await connection.scalar(select(func.pg_advisory_unlock(key)))
