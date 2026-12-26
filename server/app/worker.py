"""A thread that sends refunds and emails, and asks about payments.

It sleeps until there is an unpaid order or something to send, so an
idle shop leaves the database asleep.
"""

import logging
from collections.abc import Iterator
from threading import Event, Thread

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import payments
from app.db import get_engine

EVERY = 60

log = logging.getLogger("uvicorn.error")
wake = Event()


def wake_after() -> Iterator[None]:
    """Wake the worker once a request has saved its change."""
    yield
    wake.set()


def work() -> None:
    while True:
        wake.wait()
        wake.clear()
        more = True
        while more:
            try:
                with Session(get_engine()) as session:
                    more = payments.catch_up(session)
            except SQLAlchemyError as error:
                log.error("Catching up failed: %s", type(error).__name__)
            if more:
                # Wakes early when a new order needs looking after.
                wake.wait(EVERY)
                wake.clear()


def start() -> None:
    Thread(target=work, daemon=True).start()
    # There may be something left from before the shop last slept.
    wake.set()
