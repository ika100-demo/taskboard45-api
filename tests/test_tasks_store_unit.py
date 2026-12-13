from datetime import date

from taskboard45_api.tasks import TaskStore, get_task_store


def test_add_and_order() -> None:
    store = TaskStore()
    first = store.add("one", None)
    second = store.add("two", date(2027, 1, 15))
    assert store.list() == [first, second]
    assert second.due_date == date(2027, 1, 15)


def test_unique_ids() -> None:
    store = TaskStore()
    ids = {store.add("t", None).id for _ in range(20)}
    assert len(ids) == 20


def test_clear() -> None:
    store = TaskStore()
    store.add("one", None)
    store.clear()
    assert store.list() == []


def test_list_returns_copy() -> None:
    store = TaskStore()
    store.add("one", None)
    listed = store.list()
    listed.clear()
    assert len(store.list()) == 1


def test_singleton() -> None:
    assert get_task_store() is get_task_store()
