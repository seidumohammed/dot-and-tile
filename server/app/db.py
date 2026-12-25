"""The database connection.

A request runs in several steps, each on a thread from a small group,
and keeps its connection between them. If there were more requests than
connections, some would keep a connection while they wait for a
thread, and the rest would keep the threads while they wait for a
connection. Nothing would move. So a request waits at the door instead.
"""

from asyncio import Semaphore
from collections.abc import AsyncIterator
from functools import lru_cache

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.settings import get_settings

AT_ONCE = 10
# Paystack can be slow. Its requests may fill half of the places, so
# there is always room for people who are looking around.
PAYING_AT_ONCE = 5

door = Semaphore(AT_ONCE)
paying_door = Semaphore(PAYING_AT_ONCE)


@lru_cache
def get_engine() -> Engine:
    # The live database is small and sleeps when idle, so keep few
    # connections and check each one before using it.
    return create_engine(
        get_settings().database_url,
        pool_size=5,
        # One more than the requests need, for the worker.
        max_overflow=AT_ONCE + 1 - 5,
        pool_pre_ping=True,
    )


async def get_session() -> AsyncIterator[Session]:
    async with door:
        session = Session(get_engine())
        try:
            yield session
        finally:
            await run_in_threadpool(session.close)


async def wait_to_pay() -> AsyncIterator[None]:
    """Wait for a place among the requests that may ask Paystack."""
    async with paying_door:
        yield
