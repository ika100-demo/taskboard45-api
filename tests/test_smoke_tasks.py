"""Smoke tests for spec 001 (AC-001.1, AC-001.3): base URL only."""

from __future__ import annotations

import json
import urllib.request
import uuid

import pytest


def _call(base: str, method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        return response.status, json.load(response)


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    status, body = _call(
        smoke_base_url, "POST", "/tasks", {"title": title, "due_date": "2027-01-15"}
    )
    assert status == 201
    assert body["id"]
    assert body["title"] == title
    assert body["due_date"] == "2027-01-15"


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_list_tasks_order(smoke_base_url: str) -> None:  # AC-001.3
    t1, t2 = f"smoke-{uuid.uuid4()}", f"smoke-{uuid.uuid4()}"
    _, a = _call(smoke_base_url, "POST", "/tasks", {"title": t1})
    _, b = _call(smoke_base_url, "POST", "/tasks", {"title": t2})
    status, tasks = _call(smoke_base_url, "GET", "/tasks")
    assert status == 200
    mine = [t for t in tasks if t["title"] in (t1, t2)]
    assert mine == [a, b]


@pytest.mark.smoke
def test_smoke_list_tasks_readonly(smoke_base_url: str) -> None:  # AC-001.3
    status, tasks = _call(smoke_base_url, "GET", "/tasks")
    assert status == 200
    assert isinstance(tasks, list)
