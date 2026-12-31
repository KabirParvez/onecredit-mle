import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from pgvector.psycopg import register_vector


def get_database_url() -> str:
    port = os.getenv("POSTGRES_PORT", "5432")

    return os.getenv(
        "DATABASE_URL",
        f"postgresql://postgres:postgres@localhost:{port}/companies",
    )


@contextmanager
def connect():
    with psycopg.connect(
        get_database_url(),
        autocommit=True,
        connect_timeout=5,
        row_factory=dict_row,
    ) as connection:

        register_vector(connection)

        yield connection