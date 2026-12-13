"""Task endpoints."""

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException

from taskboard45_api.tasks.models import Task, TaskCreate
from taskboard45_api.tasks.repository import StorageUnavailable, TaskRepository
from taskboard45_api.tasks.store import get_task_store

router = APIRouter(tags=["tasks"])
logger = structlog.get_logger(__name__)

StoreDep = Annotated[TaskRepository, Depends(get_task_store)]

_UNAVAILABLE_DETAIL = "Task storage unavailable"


def _unavailable(operation: str, exc: StorageUnavailable) -> HTTPException:
    logger.error("task_storage_unavailable", operation=operation, error=type(exc).__name__)
    return HTTPException(status_code=503, detail=_UNAVAILABLE_DETAIL)


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(body: TaskCreate, store: StoreDep) -> Task:
    try:
        task = store.add(body.title, body.due_date)
    except StorageUnavailable as exc:
        raise _unavailable("create", exc) from exc
    logger.info("task_created", task_id=task.id)
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(store: StoreDep) -> list[Task]:
    try:
        return store.list()
    except StorageUnavailable as exc:
        raise _unavailable("list", exc) from exc
