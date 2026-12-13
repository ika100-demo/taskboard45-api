"""Task models."""

import re
from datetime import date
from typing import Annotated, Any

from pydantic import BaseModel, StringConstraints, field_validator

Title = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=200),
]

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TaskCreate(BaseModel):
    title: Title
    due_date: date | None = None

    @field_validator("due_date", mode="before")
    @classmethod
    def _only_iso_date_strings(cls, value: Any) -> Any:
        """Accept None or a YYYY-MM-DD string; reject datetimes, timestamps, non-strings."""
        if value is None:
            return None
        if isinstance(value, str) and _ISO_DATE.fullmatch(value):
            return value
        raise ValueError("due_date must be a YYYY-MM-DD string or null")


class Task(BaseModel):
    id: str
    title: str
    due_date: date | None
