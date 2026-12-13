"""Acceptance tests for spec 001: create and list tasks in memory."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from taskboard45_api.main import app


@pytest.fixture()
def tclient() -> Iterator[TestClient]:
    """A client with a fresh task store when the module exists (lazy import)."""
    try:
        from taskboard45_api.tasks import TaskStore, get_task_store
    except ImportError:
        yield TestClient(app)
        return
    store = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: store
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def _list(c: TestClient) -> list[dict]:
    r = c.get("/tasks")
    assert r.status_code == 200
    return r.json()


def test_ac_001_1_create_task_with_due_date(tclient):  # AC-001.1
    r = tclient.post("/tasks", json={"title": "Buy milk", "due_date": "2027-01-15"})
    assert r.status_code == 201
    body = r.json()
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2027-01-15"


def test_ac_001_2_due_date_optional(tclient):  # AC-001.2
    r = tclient.post("/tasks", json={"title": "Buy milk"})
    assert r.status_code == 201
    assert r.json()["due_date"] is None
    r = tclient.post("/tasks", json={"title": "Buy milk", "due_date": None})
    assert r.status_code == 201
    assert r.json()["due_date"] is None


def test_ac_001_3_list_in_creation_order(tclient):  # AC-001.3
    a = tclient.post("/tasks", json={"title": "first", "due_date": "2027-01-15"})
    b = tclient.post("/tasks", json={"title": "second"})
    assert a.status_code == 201 and b.status_code == 201
    assert _list(tclient) == [a.json(), b.json()]


def test_ac_001_4_empty_list(tclient):  # AC-001.4
    assert _list(tclient) == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": 123},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
    ],
    ids=["missing", "not-string", "empty", "whitespace", "too-long"],
)
def test_ac_001_5_invalid_title(tclient, payload):  # AC-001.5
    r = tclient.post("/tasks", json=payload)
    assert r.status_code == 422
    assert any(e["loc"][-1] == "title" for e in r.json()["detail"])
    assert _list(tclient) == []


@pytest.mark.parametrize("value", ["tomorrow", "2027-02-30", "2027-01-15T10:00:00"])
def test_ac_001_6_invalid_due_date(tclient, value):  # AC-001.6
    r = tclient.post("/tasks", json={"title": "Buy milk", "due_date": value})
    assert r.status_code == 422
    assert any(e["loc"][-1] == "due_date" for e in r.json()["detail"])
    assert _list(tclient) == []
