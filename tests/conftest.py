"""Shared pytest fixtures."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from scripts.contract_pytest import Send
from taskboard45_api.main import app
from taskboard45_api.tasks import TaskStore, get_task_store


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)


@pytest.fixture()
def contract_send() -> Iterator[Send]:
    """Post through the app with an in-memory store, so the contract check needs no database."""
    store = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: store
    test_client = TestClient(app)

    def send(endpoint: str, body: dict[str, Any]) -> tuple[int, Any]:
        method, path = endpoint.split(" ", 1)
        response = test_client.request(method, path, json=body)
        try:
            return response.status_code, response.json()
        except ValueError:
            return response.status_code, response.text

    try:
        yield send
    finally:
        app.dependency_overrides.pop(get_task_store, None)
