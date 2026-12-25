"""Create this project's databases on a PostgreSQL you already run.

    python scripts/dev_db.py

Makes a user called dot_tile and two databases, dot_tile and
dot_tile_test. Nothing else on the server is changed, and running it
again does no harm. Needs PostgreSQL 15 or later.

By default it looks for a development server on port 5441. Set
ADMIN_DATABASE_URL to use another one. The passwords here are for a
server that only this computer can reach.
"""

import os

import psycopg

ADMIN = os.environ.get(
    "ADMIN_DATABASE_URL",
    "postgresql://postgres:dev_super@127.0.0.1:5441/postgres",
)


def exists(cursor: psycopg.Cursor, query: str, name: str) -> bool:
    return cursor.execute(query, (name,)).fetchone() is not None


def main() -> None:
    with psycopg.connect(ADMIN, autocommit=True) as connection:
        cursor = connection.cursor()
        role = "SELECT 1 FROM pg_roles WHERE rolname = %s"
        if not exists(cursor, role, "dot_tile"):
            cursor.execute(
                "CREATE ROLE dot_tile LOGIN PASSWORD 'dev_dot_tile'"
            )
        database = "SELECT 1 FROM pg_database WHERE datname = %s"
        for name in ("dot_tile", "dot_tile_test"):
            if not exists(cursor, database, name):
                cursor.execute(f"CREATE DATABASE {name} OWNER dot_tile")
    print("The databases dot_tile and dot_tile_test are ready")


if __name__ == "__main__":
    main()
