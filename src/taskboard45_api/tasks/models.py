"""Task models."""

from datetime import date
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

Title = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=200),
]


class TaskCreate(BaseModel):
    title: Title
    due_date: Annotated[date | None, Field(strict=True)] = None


class Task(BaseModel):
    id: str
    title: str
    due_date: date | None
