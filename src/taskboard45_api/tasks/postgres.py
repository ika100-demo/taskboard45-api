"""Postgres-backed task store (psycopg 3 with a connection pool)."""

import os
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

import psycopg
from psycopg import Connection
from psycopg.rows import TupleRow
from psycopg_pool import ConnectionPool

from taskboard45_api.tasks.models import Task
from taskboard45_api.tasks.repository import StorageUnavailable

_SCHEMA_LOCK_KEY = 4545002
_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS tasks (
    seq        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         UUID         NOT NULL UNIQUE,
    title      VARCHAR(200) NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   DATE,
    created_at TIMESTAMPTZ  NOT NULL DEFAULT now()
)
"""


class PostgresTaskStore:
    def __init__(
        self,
        conninfo: str = "",
        *,
        connect_timeout: int = 2,
        statement_timeout_ms: int = 2000,
        pool_timeout: float = 1.5,
        max_size: int = 5,
    ) -> None:
        self._pool: ConnectionPool[Connection[TupleRow]] = ConnectionPool(
            conninfo,
            min_size=1,
            max_size=max_size,
            timeout=pool_timeout,
            open=False,
            # Give up background retries quickly: an empty pool then starts a fresh attempt
            # on the next request, so recovery after an outage does not wait on a long backoff.
            reconnect_timeout=1.0,
            check=ConnectionPool.check_connection,
            kwargs={
                "connect_timeout": connect_timeout,
                "options": f"-c statement_timeout={statement_timeout_ms}",
            },
        )
        self._open_lock = threading.Lock()
        self._opened = False
        self._schema_ready = False

    def _ensure_open(self) -> None:
        if self._opened:
            return
        with self._open_lock:
            if not self._opened:
                self._pool.open(wait=False)
                self._opened = True

    @contextmanager
    def _connection(self) -> Iterator[Connection[TupleRow]]:
        self._ensure_open()
        try:
            with self._pool.connection() as conn:
                yield conn
        except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
            raise StorageUnavailable("task storage unavailable") from exc

    def ensure_schema(self) -> None:
        with self._connection() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK_KEY,))
            conn.execute(_CREATE_TABLE)
        self._schema_ready = True

    def _prepare(self) -> None:
        if not self._schema_ready:
            self.ensure_schema()

    def add(self, title: str, due_date: date | None) -> Task:
        self._prepare()
        with self._connection() as conn:
            row = conn.execute(
                "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s) "
                "RETURNING id, title, due_date",
                (uuid.uuid4(), title, due_date),
            ).fetchone()
        if row is None:  # pragma: no cover - INSERT ... RETURNING always yields a row
            raise StorageUnavailable("task storage returned no row")
        return Task(id=str(row[0]), title=row[1], due_date=row[2])

    def list(self) -> list[Task]:
        self._prepare()
        with self._connection() as conn:
            rows = conn.execute("SELECT id, title, due_date FROM tasks ORDER BY seq").fetchall()
        return [Task(id=str(r[0]), title=r[1], due_date=r[2]) for r in rows]

    def clear(self) -> None:
        self._prepare()
        with self._connection() as conn:
            conn.execute("DELETE FROM tasks")

    def close(self) -> None:
        with self._open_lock:
            if self._opened:
                self._pool.close()


def store_from_env() -> PostgresTaskStore:
    return PostgresTaskStore(os.environ.get("DATABASE_URL", ""))


__all__ = ["PostgresTaskStore", "store_from_env"]
