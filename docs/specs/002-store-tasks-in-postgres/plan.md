---
spec_id: 002-store-tasks-in-postgres
shape: service-python
spec_hash: 260d4fb3f17d
summary: Persist tasks in Postgres (psycopg 3 pool, self-created table) with a 503 on storage failure
tasks:
  - id: t1
    title: Add psycopg, psycopg-pool, pytest-postgresql and the devbox postgresql package
    files: [pyproject.toml, uv.lock, devbox.json, devbox.lock]
    covers: []
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Add TaskRepository protocol and PostgresTaskStore
    files: [src/taskboard45_api/tasks/repository.py, src/taskboard45_api/tasks/postgres.py, tests/test_tasks_postgres_unit.py, docs/env-vars.md, docs/project-notes.md]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6]
    parallel_safe: true
    depends_on: [t1]
    done: true
  - id: t3
    title: Wire the Postgres store into the app, map storage failure to 503
    files: [src/taskboard45_api/tasks/store.py, src/taskboard45_api/tasks/router.py, src/taskboard45_api/tasks/__init__.py, src/taskboard45_api/main.py, tests/conftest.py, tests/test_tasks_router_unit.py]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6]
    parallel_safe: true
    depends_on: [t2]
    done: true
---

# Plan — 002 Store tasks in Postgres

Contract, signatures, schema and test seams are in [design.md](design.md).

## t1 — Add psycopg, psycopg-pool, pytest-postgresql and the devbox postgresql package

**Files:** pyproject.toml, uv.lock, devbox.json, devbox.lock
**Covers:** none (packages only)
**Goal:** Make the driver, the pool and the test database available before the acceptance tests import them.

**Implementation notes:**
- `pyproject.toml` `dependencies`: add `psycopg[binary]>=3.2` and `psycopg-pool>=3.2`. `dev` extra: add `pytest-postgresql>=7.0`.
- Regenerate `uv.lock` through devbox (`devbox run -- uv lock`), never a bare `uv add`.
- `devbox.json` `packages`: add `postgresql@16` (provides `pg_ctl`/`initdb`/`pg_config` for `pytest-postgresql`, locally and in the CI `test` job). Do not touch the template's `scripts`. Refresh `devbox.lock` with `devbox install`.
- `devbox run audit` must stay green on the new lock.

**Done when:** `devbox run quality` and `devbox run audit` are green and `devbox run -- pg_ctl --version` prints 16.x.

## t2 — Add TaskRepository protocol and PostgresTaskStore

**Files:** src/taskboard45_api/tasks/repository.py, src/taskboard45_api/tasks/postgres.py, tests/test_tasks_postgres_unit.py, docs/env-vars.md, docs/project-notes.md
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6
**Goal:** The storage layer: a Postgres store that persists tasks, orders them by a hidden identity column, creates its table idempotently and turns every connection or timeout failure into `StorageUnavailable`.

**Implementation notes:**
- `repository.py`: `StorageUnavailable(Exception)` and `TaskRepository(Protocol)` with `add` and `list`, as in design.md.
- `postgres.py`: `PostgresTaskStore` per design.md. `psycopg_pool.ConnectionPool(conninfo, min_size=1, max_size=max_size, timeout=pool_timeout, open=False, check=ConnectionPool.check_connection, kwargs={"connect_timeout": connect_timeout, "options": f"-c statement_timeout={statement_timeout_ms}"})`; open it lazily with `open(wait=False)` under a `threading.Lock`; the constructor never connects.
- `ensure_schema()`: one transaction with `pg_advisory_xact_lock(4545002)` then the `CREATE TABLE IF NOT EXISTS tasks` of design.md; sets `_schema_ready`. `add`/`list`/`clear` call it first while `_schema_ready` is false.
- `add`: `uuid.uuid4()`, one parameterized `INSERT ... RETURNING id, title, due_date` inside `with pool.connection()`; return `Task(id=str(id), ...)`. `list`: `SELECT id, title, due_date FROM tasks ORDER BY seq`. `clear`: `DELETE FROM tasks`.
- Wrap every database call: `except (psycopg.OperationalError, psycopg.InterfaceError) as exc: raise StorageUnavailable(...) from exc`. Never put the conninfo in a message or log.
- `store_from_env()` reads `DATABASE_URL`, default `""` (libpq then reads the `PG*` variables).
- Unit tests with `pytest-postgresql`'s `postgresql` fixture: schema is idempotent (call twice, two stores at once); add/list round trip with `None` and a date; order by insertion; a second store on the same database sees the same list; `seq` is not in the result; `OutageProxy` cut gives `StorageUnavailable` within about 2 s and restore recovers without a new store; a `LOCK TABLE` held in another connection gives `StorageUnavailable` after about 3 s and stores nothing; `close()` is idempotent; constructing a store against a closed port does not raise. Close every store in teardown.
- `docs/env-vars.md`: a `## Database` section with `DATABASE_URL` (example `postgresql://<host>:5432/<db>`, no credentials) and the `PG*` fallback, plus the fixed timeouts.
- `docs/project-notes.md` (create): the devbox `postgresql@16` package and `pytest-postgresql` are the test database; the table is self-created (no Alembic) until a schema change needs migrations.
- Full mypy strict typing.

**Done when:** `tests/test_tasks_postgres_unit.py` passes under `devbox run test-fast` and `devbox run quality` is green. The acceptance tests for AC-002.x still fail: the app is not wired yet.

## t3 — Wire the Postgres store into the app, map storage failure to 503

**Files:** src/taskboard45_api/tasks/store.py, src/taskboard45_api/tasks/router.py, src/taskboard45_api/tasks/__init__.py, src/taskboard45_api/main.py, tests/conftest.py, tests/test_tasks_router_unit.py
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6
**Goal:** The endpoints read and write Postgres, answer the contract's exact `503` on storage failure, and the app creates the table at startup without ever becoming unready because of the database.

**Implementation notes:**
- `store.py`: keep the in-memory `TaskStore` as is (it satisfies `TaskRepository`; spec 001 tests inject it). `get_task_store()` becomes `@functools.cache` returning `store_from_env()`, typed `-> TaskRepository`; `get_task_store() is get_task_store()` keeps holding.
- `router.py`: `StoreDep = Annotated[TaskRepository, Depends(get_task_store)]`; in both handlers catch `StorageUnavailable`, log `task_storage_unavailable` (`operation`, `error` class name), raise `HTTPException(status_code=503, detail="Task storage unavailable")`. Keep `task_created` logging without the title. No other handler changes; validation stays before the store call.
- `__init__.py`: also export `PostgresTaskStore`, `TaskRepository`, `StorageUnavailable`.
- `main.py`: pass a `lifespan` to `FastAPI(...)` as in design.md: when `DATABASE_URL` or `PGHOST` is set, `await run_in_threadpool(get_task_store().ensure_schema)`, on `StorageUnavailable` log `task_schema_deferred` and continue; on shutdown close the store (`close` only if it has one, since the protocol has none: check `isinstance(store, PostgresTaskStore)`). `/health` and `/ready` unchanged.
- `tests/conftest.py`: override `contract_send` to post through `TestClient(app)` with `app.dependency_overrides[get_task_store] = lambda: TaskStore()` (in-memory), removing the override afterwards, so the contract check needs no database. Keep the `client` fixture.
- `tests/test_tasks_router_unit.py`: a fake repository raising `StorageUnavailable` gives `503` with exactly `{"detail": "Task storage unavailable"}` on both endpoints; `/health` and `/ready` stay `200`; a lifespan run with no `DATABASE_URL`/`PGHOST` makes no connection; with `DATABASE_URL` pointing at a closed port startup still completes.
- `tests/test_tasks.py` (spec 001) and `tests/test_tasks_store_unit.py` must keep passing unchanged.

**Done when:** the acceptance tests for AC-002.1 to AC-002.6, the spec 001 acceptance tests, the contract check and the existing smoke tests (against a local run with `DATABASE_URL`) pass, and `devbox run ci` is green.
