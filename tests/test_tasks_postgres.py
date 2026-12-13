"""Acceptance tests for spec 002: tasks stored in Postgres (restart, instances, outage, shapes)."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from scripts.outage_proxy import OutageProxy
from taskboard45_api.main import app

UNAVAILABLE = {"detail": "Task storage unavailable"}


def _url(postgresql: Any) -> str:
    info = postgresql.info
    auth = info.user + (f":{info.password}" if info.password else "")
    return f"postgresql://{auth}@{info.host}:{info.port}/{info.dbname}"


@pytest.fixture()
def db_url(postgresql: Any) -> str:
    """A URL of a fresh, empty database."""
    return _url(postgresql)


@pytest.fixture()
def make_store() -> Iterator[Callable[[str], Any]]:
    """Build PostgresTaskStore objects (lazy import) and close them on teardown."""
    from taskboard45_api.tasks import PostgresTaskStore

    stores: list[Any] = []

    def build(url: str) -> Any:
        store = PostgresTaskStore(url)
        stores.append(store)
        return store

    try:
        yield build
    finally:
        for store in stores:
            store.close()


@contextmanager
def _serving(store: Any) -> Iterator[TestClient]:
    from taskboard45_api.tasks import get_task_store

    app.dependency_overrides[get_task_store] = lambda: store
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def _list(c: TestClient) -> list[dict]:
    r = c.get("/tasks")
    assert r.status_code == 200
    return r.json()


def test_ac_002_1_task_survives_restart(db_url, make_store):  # AC-002.1
    first = make_store(db_url)
    with _serving(first) as c:
        r = c.post("/tasks", json={"title": "Buy milk", "due_date": "2027-01-15"})
        assert r.status_code == 201
        created = r.json()
    first.close()

    second = make_store(db_url)
    with _serving(second) as c:
        listed = _list(c)
    assert len(listed) == 1
    assert listed[0]["id"] == created["id"]
    assert listed[0]["title"] == "Buy milk"
    assert listed[0]["due_date"] == "2027-01-15"


def test_ac_002_2_two_instances_same_list_and_order(db_url, make_store):  # AC-002.2
    one = make_store(db_url)
    two = make_store(db_url)
    with _serving(one) as c:
        a = c.post("/tasks", json={"title": "first", "due_date": "2027-01-15"})
        assert a.status_code == 201
    with _serving(two) as c:
        b = c.post("/tasks", json={"title": "second"})
        assert b.status_code == 201
        list_two = _list(c)
    with _serving(one) as c:
        list_one = _list(c)
    assert list_one == list_two == [a.json(), b.json()]


def test_ac_002_3_unreachable_database_answers_503(db_url, make_store):  # AC-002.3
    with OutageProxy.for_url(db_url) as proxy:
        store = make_store(proxy.url)
        with _serving(store) as c:
            assert c.post("/tasks", json={"title": "before"}).status_code == 201
            proxy.cut()
            r = c.post("/tasks", json={"title": "during"})
            assert r.status_code == 503
            assert r.json() == UNAVAILABLE
            r = c.get("/tasks")
            assert r.status_code == 503
            assert r.json() == UNAVAILABLE
            assert c.get("/health").status_code == 200
            assert c.get("/ready").status_code == 200
            proxy.restore()
            assert [t["title"] for t in _list(c)] == ["before"]


def test_ac_002_3_slow_database_answers_503_after_statement_timeout(db_url, make_store):  # AC-002.3
    import psycopg

    store = make_store(db_url)
    store.ensure_schema()
    locker = psycopg.connect(db_url)
    try:
        locker.execute("LOCK TABLE tasks IN ACCESS EXCLUSIVE MODE")
        with _serving(store) as c:
            start = time.monotonic()
            r = c.get("/tasks")
            elapsed = time.monotonic() - start
            assert r.status_code == 503
            assert r.json() == UNAVAILABLE
            assert 2.0 <= elapsed < 5.0
            assert c.get("/health").status_code == 200
            assert c.get("/ready").status_code == 200
    finally:
        locker.close()


def test_ac_002_4_failed_create_leaves_no_task(db_url, make_store):  # AC-002.4
    import threading

    import psycopg

    with OutageProxy.for_url(db_url) as proxy:
        store = make_store(proxy.url)
        with _serving(store) as c:
            assert c.post("/tasks", json={"title": "kept"}).status_code == 201
            result: dict[str, Any] = {}

            def create() -> None:
                result["r"] = c.post("/tasks", json={"title": "lost"})

            # A separate session (direct, not via the proxy) holds the table lock, so the
            # INSERT is sent and blocks; the database then goes away while it is in flight.
            locker = psycopg.connect(db_url, autocommit=True)
            worker = threading.Thread(target=create, daemon=True)
            try:
                locker.execute("BEGIN")
                locker.execute("LOCK TABLE tasks IN ACCESS EXCLUSIVE MODE")
                worker.start()
                deadline = time.monotonic() + 10
                blocked = 0
                while time.monotonic() < deadline and not blocked:
                    # pg_stat_activity is snapshot-cached inside the open transaction
                    locker.execute("SELECT pg_stat_clear_snapshot()")
                    row = locker.execute(
                        "SELECT count(*) FROM pg_stat_activity"
                        " WHERE wait_event_type = 'Lock' AND query ILIKE 'INSERT INTO tasks%'"
                    ).fetchone()
                    blocked = row[0] if row else 0
                    if not blocked:
                        time.sleep(0.05)
                assert blocked, "the INSERT never reached the database"
                proxy.cut()
            finally:
                locker.close()  # releases the lock; the orphaned INSERT can never commit
                worker.join(10)
            assert not worker.is_alive()
            r = result["r"]
            assert r.status_code == 503
            assert r.json() == UNAVAILABLE
            proxy.restore()
            titles = [t["title"] for t in _list(c)]
    assert "lost" not in titles
    assert titles == ["kept"]


def test_ac_002_5_empty_database_lists_empty_array(db_url, make_store):  # AC-002.5
    with _serving(make_store(db_url)) as c:
        r = c.get("/tasks")
    assert r.status_code == 200
    assert r.json() == []


def test_ac_002_6_exact_keys_trimmed_title_oldest_first(db_url, make_store):  # AC-002.6
    with _serving(make_store(db_url)) as c:
        a = c.post("/tasks", json={"title": "  first  ", "due_date": "2027-01-15"})
        b = c.post("/tasks", json={"title": "second", "extra": "ignored"})
        assert a.status_code == 201 and b.status_code == 201
        for created in (a.json(), b.json()):
            assert set(created) == {"id", "title", "due_date"}
        assert a.json()["title"] == "first"
        assert a.json()["due_date"] == "2027-01-15"
        assert b.json()["due_date"] is None
        listed = _list(c)
    assert listed == [a.json(), b.json()]
    assert all(set(t) == {"id", "title", "due_date"} for t in listed)


@pytest.mark.parametrize(
    "payload",
    [{}, {"title": 123}, {"title": ""}, {"title": "   "}, {"title": "x" * 201}],
    ids=["missing", "not-string", "empty", "whitespace", "too-long"],
)
def test_ac_002_6_invalid_title_is_422_and_stores_nothing(db_url, make_store, payload):  # AC-002.6
    with _serving(make_store(db_url)) as c:
        r = c.post("/tasks", json=payload)
        assert r.status_code == 422
        assert any(e["loc"][-1] == "title" for e in r.json()["detail"])
        assert _list(c) == []


@pytest.mark.parametrize("value", ["tomorrow", "2027-02-30", "2027-01-15T10:00:00"])
def test_ac_002_6_invalid_due_date_is_422_and_stores_nothing(db_url, make_store, value):  # AC-002.6
    with _serving(make_store(db_url)) as c:
        r = c.post("/tasks", json={"title": "Buy milk", "due_date": value})
        assert r.status_code == 422
        assert any(e["loc"][-1] == "due_date" for e in r.json()["detail"])
        assert _list(c) == []
