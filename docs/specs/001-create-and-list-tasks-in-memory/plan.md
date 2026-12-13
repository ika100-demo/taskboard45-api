---
spec_id: 001-create-and-list-tasks-in-memory
shape: service-python
spec_hash: ca4e6f50543f
summary: In-memory POST /tasks and GET /tasks with title and optional due date
tasks:
  - id: t1
    title: Add task models and in-memory TaskStore
    files: [src/taskboard45_api/tasks/__init__.py, src/taskboard45_api/tasks/models.py, src/taskboard45_api/tasks/store.py, tests/test_tasks_models_unit.py, tests/test_tasks_store_unit.py]
    covers: [AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Expose POST /tasks and GET /tasks and mount the router
    files: [src/taskboard45_api/tasks/router.py, src/taskboard45_api/tasks/__init__.py, src/taskboard45_api/main.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6]
    parallel_safe: true
    depends_on: [t1]
    done: true
---

# Plan — 001 Create and list tasks in memory

The contract, signatures and validation choices are in [design.md](design.md).

## t1 — Add task models and in-memory TaskStore

**Files:** src/taskboard45_api/tasks/__init__.py, src/taskboard45_api/tasks/models.py, src/taskboard45_api/tasks/store.py, tests/test_tasks_models_unit.py, tests/test_tasks_store_unit.py
**Covers:** AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6
**Goal:** Add the request and response models, which hold all validation rules, and the process-local store that keeps tasks in creation order, as the design specifies.

**Implementation notes:**
- `models.py`: `TaskCreate` takes `title` with the constraints `strict=True, strip_whitespace=True, min_length=1, max_length=200` and `due_date: Annotated[date | None, Field(strict=True)] = None`. It keeps the default `extra="ignore"`. `Task` has `id: str`, `title: str` and `due_date: date | None`.
- `store.py`: `TaskStore` holds a list guarded by `threading.Lock`. `add(title, due_date)` assigns `str(uuid.uuid4())`, appends the task and returns it. `list()` returns a copy in insertion order, and `clear()` empties it. `get_task_store()` returns a module-level singleton.
- For now `tasks/__init__.py` re-exports `TaskStore`, `get_task_store`, `Task` and `TaskCreate`. t2 adds `router`.
- Unit tests (`model_validate_json`): `"  Buy milk  "` becomes `"Buy milk"`. These are rejected: an empty title, a whitespace-only title, a title of 201 characters, a non-string title, `"tomorrow"`, `"2027-02-30"`, `"2027-01-15T10:00:00"`, `"2027-01-15T00:00:00"` and an integer timestamp. A missing `due_date` and `null` both give `None`, and unknown fields are ignored. Store tests check order, unique ids, `clear()` and that `list()` returns a copy.
- Stay at full type coverage for `devbox run typecheck`.

**Done when:** both unit test files pass and `devbox run quality` is green. The acceptance tests still fail, because there is no route yet.

## t2 — Expose POST /tasks and GET /tasks and mount the router

**Files:** src/taskboard45_api/tasks/router.py, src/taskboard45_api/tasks/__init__.py, src/taskboard45_api/main.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6
**Goal:** Serve the two endpoints exactly as the contract in design.md describes and mount them in the app.

**Implementation notes:**
- `router.py`: `router = APIRouter(tags=["tasks"])`. `POST /tasks` uses `status_code=201` and `response_model=Task`, and `GET /tasks` uses `response_model=list[Task]`. Both take the store through `Depends(get_task_store)`. Handlers are sync `def`.
- Add `router` to the exports in `tasks/__init__.py`.
- `main.py`: `from .tasks import router as tasks_router`, then `app.include_router(tasks_router)` after the middleware setup. Leave the health, ready, ping and metrics endpoints unchanged.
- Log each create with structlog (`task_created`, `task_id`), never the title. Keep logs structured, with no user content.
- Add no other error handler. The native FastAPI 422 is the contract (A6), and validation runs before the handler, so a rejected request stores nothing.

**Done when:** the acceptance tests for AC-001.1 to AC-001.6 pass, including the smoke tests for AC-001.1 and AC-001.3 against a local run, and `devbox run ci` is green.
