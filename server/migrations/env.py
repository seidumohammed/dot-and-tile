"""Run migrations against the database named in the settings."""

from alembic import context
from sqlalchemy import Connection

from app.db import get_engine
from app.models import Base


def run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


# Tests pass in a connection to their own database.
given = context.config.attributes.get("connection")
if given is not None:
    run(given)
else:
    with get_engine().connect() as connection:
        run(connection)
