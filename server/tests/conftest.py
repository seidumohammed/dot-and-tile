import os
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, create_engine, event, text
from sqlalchemy.orm import Session

from app.db import get_session
from app.main import app
from app.settings import get_settings
from seed.load import load

# A developer's own .env must not change what the tests see.
get_settings().paystack_secret_key = ""

SERVER = Path(__file__).resolve().parent.parent
URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://dot_tile:dev_dot_tile@127.0.0.1:5441/dot_tile_test",
)


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """Build the test database from the migrations, then fill it."""
    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.exit("Refusing to wipe a database not ending in _test")
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    config = Config(SERVER / "alembic.ini")
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    with Session(engine) as session, session.begin():
        load(session)
    yield engine
    engine.dispose()


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """Give each test a transaction that is undone afterwards."""
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()


@pytest.fixture
def session(connection: Connection) -> Iterator[Session]:
    with Session(
        connection, join_transaction_mode="create_savepoint"
    ) as session:
        yield session


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def count_queries(
    connection: Connection,
) -> Callable[[], AbstractContextManager[list[str]]]:
    """Return a tool that lists the queries made while it is open."""

    @contextmanager
    def listen() -> Iterator[list[str]]:
        seen = []

        def note(_c, _cursor, statement, *_rest) -> None:
            if statement.lstrip().startswith(("SELECT", "WITH")):
                seen.append(statement)

        event.listen(connection, "before_cursor_execute", note)
        try:
            yield seen
        finally:
            event.remove(connection, "before_cursor_execute", note)

    return listen
