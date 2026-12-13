import json
from datetime import date

import pytest
from pydantic import ValidationError

from taskboard45_api.tasks import TaskCreate


def test_title_is_stripped() -> None:
    task = TaskCreate.model_validate_json('{"title": "  Buy milk  "}')
    assert task.title == "Buy milk"


@pytest.mark.parametrize(
    "payload",
    [
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": 5},
        {},
        {"title": "a", "due_date": "tomorrow"},
        {"title": "a", "due_date": "2027-02-30"},
        {"title": "a", "due_date": "2027-01-15T10:00:00"},
        {"title": "a", "due_date": "2027-01-15T00:00:00"},
        {"title": "a", "due_date": 1799990000},
    ],
)
def test_invalid_payload_rejected(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate_json(json.dumps(payload))


def test_max_length_title_accepted() -> None:
    assert len(TaskCreate.model_validate_json(json.dumps({"title": "x" * 200})).title) == 200


def test_valid_due_date() -> None:
    task = TaskCreate.model_validate_json('{"title": "a", "due_date": "2027-01-15"}')
    assert task.due_date == date(2027, 1, 15)


def test_missing_and_null_due_date_are_none() -> None:
    assert TaskCreate.model_validate_json('{"title": "a"}').due_date is None
    assert TaskCreate.model_validate_json('{"title": "a", "due_date": null}').due_date is None


def test_unknown_fields_ignored() -> None:
    task = TaskCreate.model_validate_json('{"title": "a", "extra": 1}')
    assert not hasattr(task, "extra")
