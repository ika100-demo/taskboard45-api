"""In-memory task store."""

import functools
import threading
import uuid
from datetime import date

from taskboard45_api.tasks.models import Task
from taskboard45_api.tasks.postgres import store_from_env
from taskboard45_api.tasks.repository import TaskRepository


class TaskStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: list[Task] = []

    def add(self, title: str, due_date: date | None) -> Task:
        task = Task(id=str(uuid.uuid4()), title=title, due_date=due_date)
        with self._lock:
            self._tasks.append(task)
        return task

    def list(self) -> list[Task]:
        with self._lock:
            return [*self._tasks]

    def clear(self) -> None:
        with self._lock:
            self._tasks.clear()


@functools.cache
def get_task_store() -> TaskRepository:
    return store_from_env()
