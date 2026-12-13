"""Task repository protocol and storage failure."""

from datetime import date
from typing import Protocol

from taskboard45_api.tasks.models import Task


class StorageUnavailable(Exception):  # noqa: N818
    """The database is unreachable or did not answer in time."""


class TaskRepository(Protocol):
    def add(self, title: str, due_date: date | None) -> Task: ...

    def list(self) -> list[Task]: ...
