# Design — 001 Create and list tasks in memory

## Decisions

- Tasks live in a `tasks` subpackage (`models.py`, `store.py`, `router.py`) mounted into the existing app with `app.include_router`. This keeps `main.py` limited to wiring and lets later storage specs swap only `store.py`.
- The store is a process-local `TaskStore` (an insertion-ordered list guarded by a `threading.Lock`, because FastAPI runs sync handlers in a thread pool). The router gets it through the FastAPI dependency `get_task_store()`, which returns a module-level singleton. Tests swap in a fresh store with `app.dependency_overrides[get_task_store]`, so AC-001.4 ("no task since start") holds in every test.
- Ids are `str(uuid.uuid4())` (A2).
- Validation stays in Pydantic v2, and errors use FastAPI's native 422 body (A6). `title` uses `strict=True, strip_whitespace=True, min_length=1, max_length=200`, so it is trimmed before the length check and stored trimmed (A4). `due_date` is `date | None` with `strict=True`. In JSON strict mode Pydantic accepts only a `YYYY-MM-DD` string. Lax mode would also accept `"2027-01-15T00:00:00"` and Unix timestamps, which AC-001.6 rejects.
- Unknown request fields are ignored (Pydantic's default `extra="ignore"`, A8).
- Follows note "In-memory means per process": the image runs one uvicorn worker (Dockerfile `CMD`, no `--workers`), and this spec adds no gitops change. The smoke tests for AC-001.1/AC-001.3 assume the dev instance runs one replica, which is the system entry's current setting. That is a constraint of the non-goal, not a new requirement.
- No ADR: every choice here is local to the feature and goes away when storage is decided.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard45_api/tasks/__init__.py` | re-exports `router`, `get_task_store`, `TaskStore` | new |
| `src/taskboard45_api/tasks/models.py` | `TaskCreate` (request) and `Task` (response) Pydantic models | new |
| `src/taskboard45_api/tasks/store.py` | `TaskStore` with `add`, `list`, `clear`; `get_task_store()` dependency | new |
| `src/taskboard45_api/tasks/router.py` | `APIRouter` with `POST /tasks`, `GET /tasks` | new |
| `src/taskboard45_api/main.py` | `app.include_router(tasks.router)` | changed |

Signatures:

```python
# models.py
Title = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=200)]
class TaskCreate(BaseModel):          # extra fields ignored
    title: Title
    due_date: Annotated[date | None, Field(strict=True)] = None
class Task(BaseModel):
    id: str
    title: str
    due_date: date | None

# store.py
class TaskStore:
    def add(self, title: str, due_date: date | None) -> Task: ...   # assigns uuid4 id, appends
    def list(self) -> list[Task]: ...                                 # copy, creation order
    def clear(self) -> None: ...
def get_task_store() -> TaskStore: ...                                # module singleton

# router.py
router = APIRouter(tags=["tasks"])
@router.post("/tasks", status_code=201, response_model=Task)
def create_task(body: TaskCreate, store: TaskStore = Depends(get_task_store)) -> Task
@router.get("/tasks", response_model=list[Task])
def list_tasks(store: TaskStore = Depends(get_task_store)) -> list[Task]
```

## Contract

`POST /tasks`, `Content-Type: application/json`

Request body:

| Field | Type | Rule |
|---|---|---|
| `title` | string, required | trimmed; 1 to 200 characters after trimming; stored trimmed |
| `due_date` | string `YYYY-MM-DD` or `null`, optional | a real calendar date; past dates allowed; missing equals `null` |
| any other field | any | ignored |

- `201` with body `{"id": "<uuid4 string>", "title": "<trimmed title>", "due_date": "YYYY-MM-DD" | null}` (AC-001.1, AC-001.2).
- `422` with FastAPI's native body when validation fails, and no task is stored (AC-001.5, AC-001.6):

```json
{"detail": [{"type": "<pydantic error type>", "loc": ["body", "title"], "msg": "<text>", "input": "<value>"}]}
```

  `loc[-1]` names the failing field: `"title"` or `"due_date"`. Error `type` values a test may see include `missing`, `string_type`, `string_too_short`, and `string_too_long` for `title`, and `date_from_datetime_parsing`, `date_parsing`, and `date_type` for `due_date`. Tests should assert the field via `loc`, not the exact `type`.

`GET /tasks`

- `200` with a JSON array of `{"id", "title", "due_date"}` objects in creation order, oldest first. Each object equals the create response (AC-001.3). The array is `[]` when the process has created no task (AC-001.4).

Test seam (for acceptance tests): `from taskboard45_api.tasks import TaskStore, get_task_store`. Override with `app.dependency_overrides[get_task_store] = lambda: fresh_store` per test, or call `get_task_store().clear()`.

## Data

Task data is held in process memory only: `list[Task]` inside `TaskStore`. There is no persistence, migration or environment variable.
