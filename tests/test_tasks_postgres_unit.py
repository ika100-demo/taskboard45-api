"""Unit tests for PostgresTaskStore against a throwaway pytest-postgresql database."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from datetime import date
from typing import Any

import psycopg
import pytest

from scripts.outage_proxy import OutageProxy
from taskboard45_api.tasks.postgres import PostgresTaskStore
from taskboard45_api.tasks.repository import StorageUnavailable


@pytest.fixture()
def db_url(postgresql: Any) -> str:
    info = postgresql.info
    auth = info.user + (f":{info.password}" if info.password else "")
    return f"postgresql://{auth}@{info.host}:{info.port}/{info.dbname}"


@pytest.fixture()
def make_store() -> Iterator[Callable[[str], PostgresTaskStore]]:
    stores: list[PostgresTaskStore] = []

    def build(url: str) -> PostgresTaskStore:
        store = PostgresTaskStore(url)
        stores.append(store)
        return store

    try:
        yield build
    finally:
        for store in stores:
            store.close()


def test_schema_is_idempotent(db_url: str, make_store: Callable[[str], PostgresTaskStore]) -> None:
    a, b = make_store(db_url), make_store(db_url)
    a.ensure_schema()
    a.ensure_schema()
    b.ensure_schema()
    assert a.list() == []


def test_round_trip_with_and_without_due_date(
    db_url: str, make_store: Callable[[str], PostgresTaskStore]
) -> None:
    store = make_store(db_url)
    plain = store.add("plain", None)
    dated = store.add("dated", date(2030, 1, 2))
    assert plain.due_date is None
    assert dated.due_date == date(2030, 1, 2)
    assert store.list() == [plain, dated]


def test_list_is_oldest_first_and_shared_between_stores(
    db_url: str, make_store: Callable[[str], PostgresTaskStore]
) -> None:
    first, second = make_store(db_url), make_store(db_url)
    created = [first.add("a", None), second.add("b", None), first.add("c", None)]
    assert first.list() == created
    assert second.list() == created


def test_result_has_no_seq(db_url: str, make_store: Callable[[str], PostgresTaskStore]) -> None:
    store = make_store(db_url)
    store.add("x", None)
    assert set(store.list()[0].model_dump()) == {"id", "title", "due_date"}


def test_clear_empties_the_table(
    db_url: str, make_store: Callable[[str], PostgresTaskStore]
) -> None:
    store = make_store(db_url)
    store.add("x", None)
    store.clear()
    assert store.list() == []


def test_outage_gives_storage_unavailable_and_recovers(
    db_url: str, make_store: Callable[[str], PostgresTaskStore]
) -> None:
    with OutageProxy.for_url(db_url) as proxy:
        store = make_store(proxy.url)
        store.add("before", None)
        proxy.cut()
        started = time.monotonic()
        with pytest.raises(StorageUnavailable):
            store.list()
        with pytest.raises(StorageUnavailable):
            store.add("during", None)
        assert time.monotonic() - started < 6
        proxy.restore()
        assert [t.title for t in store.list()] == ["before"]


def test_lock_held_elsewhere_times_out_and_stores_nothing(
    db_url: str, make_store: Callable[[str], PostgresTaskStore]
) -> None:
    store = make_store(db_url)
    store.ensure_schema()
    with psycopg.connect(db_url) as holder:
        holder.execute("LOCK TABLE tasks IN ACCESS EXCLUSIVE MODE")
        started = time.monotonic()
        with pytest.raises(StorageUnavailable):
            store.add("blocked", None)
        elapsed = time.monotonic() - started
        holder.rollback()
    assert 2.5 < elapsed < 5
    assert store.list() == []


def test_close_is_idempotent(db_url: str, make_store: Callable[[str], PostgresTaskStore]) -> None:
    store = make_store(db_url)
    store.list()
    store.close()
    store.close()


def test_close_without_use_is_fine() -> None:
    store = PostgresTaskStore("")
    store.close()
    store.close()


def test_constructing_against_a_closed_port_does_not_raise() -> None:
    store = PostgresTaskStore("postgresql://u@127.0.0.1:1/db")
    try:
        with pytest.raises(StorageUnavailable):
            store.list()
    finally:
        store.close()
