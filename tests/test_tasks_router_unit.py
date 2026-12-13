"""Router and lifespan behaviour when task storage fails (no database needed)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from taskboard45_api.main import app
from taskboard45_api.tasks import StorageUnavailable, Task, get_task_store


class FailingRepository:
    def add(self, title: str, due_date: date | None) -> Task:
        raise StorageUnavailable("down")

    def list(self) -> list[Task]:
        raise StorageUnavailable("down")


@pytest.fixture()
def failing_client() -> Iterator[TestClient]:
    app.dependency_overrides[get_task_store] = lambda: FailingRepository()
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def test_create_returns_503(failing_client: TestClient) -> None:
    response = failing_client.post("/tasks", json={"title": "x"})
    assert response.status_code == 503
    assert response.json() == {"detail": "Task storage unavailable"}


def test_list_returns_503(failing_client: TestClient) -> None:
    response = failing_client.get("/tasks")
    assert response.status_code == 503
    assert response.json() == {"detail": "Task storage unavailable"}


def test_probes_stay_up(failing_client: TestClient) -> None:
    assert failing_client.get("/health").status_code == 200
    assert failing_client.get("/ready").status_code == 200


def test_lifespan_without_database_config_makes_no_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PGHOST", raising=False)
    get_task_store.cache_clear()

    def boom() -> None:
        raise AssertionError("store must not be created")

    monkeypatch.setattr("taskboard45_api.tasks.store.store_from_env", boom)
    with TestClient(app) as test_client:
        assert test_client.get("/health").status_code == 200
    get_task_store.cache_clear()


def test_lifespan_with_closed_port_still_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@127.0.0.1:1/db")
    get_task_store.cache_clear()
    try:
        with TestClient(app) as test_client:
            assert test_client.get("/ready").status_code == 200
    finally:
        get_task_store.cache_clear()
