"""Task endpoints."""

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends

from taskboard45_api.tasks.models import Task, TaskCreate
from taskboard45_api.tasks.store import TaskStore, get_task_store

router = APIRouter(tags=["tasks"])
logger = structlog.get_logger(__name__)

StoreDep = Annotated[TaskStore, Depends(get_task_store)]


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(body: TaskCreate, store: StoreDep) -> Task:
    task = store.add(body.title, body.due_date)
    logger.info("task_created", task_id=task.id)
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(store: StoreDep) -> list[Task]:
    return store.list()
