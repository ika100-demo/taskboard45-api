# Design — 002 Store tasks in Postgres

## Decisions

- **Driver: psycopg 3 (`psycopg[binary]`) with `psycopg-pool`**, sync API. The handlers stay sync `def` (FastAPI runs them in its thread pool), the binary wheel bundles libpq so the slim runtime image needs no apt package, and `pytest-postgresql` (the test database, below) is built on the same driver. No ORM: two statements and one table do not justify SQLAlchemy. Decision outlives the feature: ADR `postgres-task-storage` (see report; to be created with `cplat adr add`).
- **Schema without Alembic.** The service creates its one table itself with `CREATE TABLE IF NOT EXISTS`, serialized across instances by `pg_advisory_xact_lock`, so two instances starting at once do not race (follows note "the service creates its table itself at startup, idempotently"). It runs once at startup (best effort) and again lazily before the first statement of a store whose schema is not yet confirmed, so an instance that started while Postgres was down recovers without a restart (AC-002.3, AC-002.4). A later schema change that needs a real migration brings Alembic in its own spec.
- **Connection from the environment.** `conninfo = os.environ.get("DATABASE_URL", "")`; an empty conninfo makes libpq read `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, which `uses: postgres` injects too. A missing or wrong configuration is not a startup error: it answers `503` like an unreachable database, so the process keeps running and stays ready.
- **Timeouts (contract "Timeouts").** libpq `connect_timeout=2`; server-side `options="-c statement_timeout=2000"`; pool checkout `timeout=1.5` s (shortened from 3 s / 2 s so the 503 stays inside the web UI's 5 s). `ConnectionPool(check=ConnectionPool.check_connection)` tests a connection on checkout and drops a broken one, and the pool discards a connection that failed inside a request, so the next request connects anew once Postgres is back.
- **Storage failure is one exception.** `psycopg.OperationalError` (which includes `QueryCanceled` from the statement timeout and `psycopg_pool.PoolTimeout`) and `psycopg.InterfaceError` are re-raised as `StorageUnavailable`. The router maps it to `HTTPException(503, "Task storage unavailable")`; any other exception stays a `500`, so programming errors are not hidden behind a 503.
- **One transaction per create.** `add` runs a single `INSERT ... RETURNING` inside `with pool.connection()`, which commits on clean exit and rolls back on error; a `503` therefore never leaves a row behind (AC-002.4).
- **Order: a hidden identity column.** `seq BIGINT GENERATED ALWAYS AS IDENTITY` gives oldest-first across instances (`ORDER BY seq`) and is never selected into the response (follows note "Oldest-first needs a server-side insertion order column that is never exposed"; AC-002.2, AC-002.6).
- **Ids stay app-generated `uuid4`**, stored as `UUID`, returned as its canonical string, so the response format of spec 001 is unchanged (AC-002.6).
- **Readiness unchanged.** `/health` and `/ready` never touch the database (follows note "Readiness must not depend on the database"; AC-002.3).
- **The in-memory `TaskStore` stays** as a second implementation of the `TaskRepository` protocol. The spec 001 acceptance tests (`tests/test_tasks.py`) inject it through `app.dependency_overrides[get_task_store]` and still guard the HTTP shapes and validation (AC-002.6); the contract check uses it too, so it runs without a database. Production wiring (`get_task_store()`) returns only the Postgres store.
- **Test database: `pytest-postgresql` plus the devbox package `postgresql@16`.** Its `postgresql_proc` (session) fixture starts a throwaway server from `pg_ctl` on a free port and `postgresql` (function) gives each test a fresh database, locally and in the unchanged CI `test` job (devbox installs `pg_ctl`). No Docker, no change to the platform-owned `ci.yml`. Recorded in `docs/project-notes.md`.
- No migration of in-memory tasks (system non-goal). No gitops change: the system already wires `uses: postgres` for this component.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard45_api/tasks/repository.py` | `TaskRepository` protocol, `StorageUnavailable` exception | new |
| `src/taskboard45_api/tasks/postgres.py` | `PostgresTaskStore` (pool, schema, add, list, clear, close), `store_from_env()` | new |
| `src/taskboard45_api/tasks/store.py` | in-memory `TaskStore` unchanged; `get_task_store()` now returns the cached `PostgresTaskStore` | changed |
| `src/taskboard45_api/tasks/router.py` | dependency typed `TaskRepository`; `StorageUnavailable` -> `503` | changed |
| `src/taskboard45_api/tasks/__init__.py` | also exports `PostgresTaskStore`, `TaskRepository`, `StorageUnavailable` | changed |
| `src/taskboard45_api/main.py` | lifespan: best-effort schema at startup, pool close at shutdown | changed |
| `tests/conftest.py` | `contract_send` override using the in-memory store | changed |

Signatures:

```python
# repository.py
class StorageUnavailable(Exception): ...            # the database is unreachable or did not answer in time

class TaskRepository(Protocol):
    def add(self, title: str, due_date: date | None) -> Task: ...
    def list(self) -> list[Task]: ...

# postgres.py
class PostgresTaskStore:
    def __init__(self, conninfo: str = "", *, connect_timeout: int = 2,
                 statement_timeout_ms: int = 2000, pool_timeout: float = 1.5,
                 max_size: int = 5) -> None: ...      # never connects; pool opened lazily (thread-safe) on first use
    def ensure_schema(self) -> None: ...              # idempotent; raises StorageUnavailable
    def add(self, title: str, due_date: date | None) -> Task: ...   # one transaction; raises StorageUnavailable
    def list(self) -> list[Task]: ...                 # ORDER BY seq; raises StorageUnavailable
    def clear(self) -> None: ...                      # DELETE FROM tasks (tests); raises StorageUnavailable
    def close(self) -> None: ...                      # closes the pool if opened; idempotent

def store_from_env() -> PostgresTaskStore: ...       # PostgresTaskStore(os.environ.get("DATABASE_URL", ""))

# store.py
@functools.cache
def get_task_store() -> TaskRepository: ...          # returns the PostgresTaskStore singleton (store_from_env())

# router.py
StoreDep = Annotated[TaskRepository, Depends(get_task_store)]
# both handlers: except StorageUnavailable -> log "task_storage_unavailable" (operation, error class name; never
# the conninfo or the title) and raise HTTPException(status_code=503, detail="Task storage unavailable")

# main.py
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # only when DATABASE_URL or PGHOST is set, so a test run never touches a developer's local Postgres
    #   try: await run_in_threadpool(get_task_store().ensure_schema)
    #   except StorageUnavailable: log "task_schema_deferred" and continue (stays ready)
    yield
    # get_task_store().close()
```

## Contract

Unchanged from spec 001 except for the new `503`; the system contract in `spec.md` is binding.

`POST /tasks`, `Content-Type: application/json`, body `{"title": string, "due_date": "YYYY-MM-DD" | null}` (`due_date` optional, unknown fields ignored).

- `201` `{"id": "<uuid4 string>", "title": "<trimmed>", "due_date": "YYYY-MM-DD" | null}` (AC-002.1, AC-002.6).
- `422` FastAPI native body `{"detail": [{"type", "loc", "msg", "input", ...}]}`, `loc[-1]` is `"title"` or `"due_date"`; rule codes `missing`, `string_type`, `string_too_short`, `string_too_long` for `title`. Validation runs before the store is called: nothing is stored, and no database is needed for a `422` (AC-002.6).
- `503` exactly `{"detail": "Task storage unavailable"}` when the database is unreachable or does not answer within connect 2 s / statement 2 s / pool checkout 1.5 s; the create is rolled back or never committed (AC-002.3, AC-002.4).

`GET /tasks`

- `200` JSON array of task objects, every task, oldest first (`ORDER BY seq`), `[]` when the table is empty; each object equals its create response; no `seq` or other column appears (AC-002.2, AC-002.5, AC-002.6).
- `503` exactly `{"detail": "Task storage unavailable"}` as above (AC-002.3).

`GET /health` -> `200 {"status": "ok"}`, `GET /ready` -> `200 {"status": "ready"}`, independent of the database (AC-002.3).

Test seams (for the acceptance tests, written before the code; import lazily as `tests/test_tasks.py` does):

- `from taskboard45_api.tasks import PostgresTaskStore, get_task_store`; per test `store = PostgresTaskStore(url)` and `app.dependency_overrides[get_task_store] = lambda: store`; call `store.close()` in teardown so the per-test database can be dropped.
- A database URL: `pytest-postgresql`'s `postgresql` fixture (fresh database per test) gives `postgresql.info` (`host`, `port`, `user`, `dbname`); build `f"host={i.host} port={i.port} user={i.user} dbname={i.dbname}"` or the `postgresql://` form.
- Restart (AC-002.1): close the first store, build a new `PostgresTaskStore(url)` against the same database (or start `uvicorn taskboard45_api.main:app` as a subprocess with `DATABASE_URL`). Two instances (AC-002.2): two `PostgresTaskStore(url)` objects, each behind its own client override in turn, or two subprocesses.
- Outage (AC-002.3, AC-002.4): `OutageProxy.for_url(url)` from `scripts/outage_proxy.py`, store built on `proxy.url`; `cut()` -> `503`, `restore()` -> next request `200`. Slow database: hold `LOCK TABLE tasks IN ACCESS EXCLUSIVE MODE` in a separate Python connection (closed in `finally`) -> `503` after about 2 s. Call `store.ensure_schema()` before taking the lock.
- Acceptance tests keep their fixtures in their own files; `tests/conftest.py` belongs to plan task t3.

## Data

Table `tasks`, created by `ensure_schema()`:

```sql
SELECT pg_advisory_xact_lock(4545002);           -- one constant key: serializes concurrent DDL
CREATE TABLE IF NOT EXISTS tasks (
    seq        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,   -- order only, never exposed
    id         UUID         NOT NULL UNIQUE,
    title      VARCHAR(200) NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   DATE,
    created_at TIMESTAMPTZ  NOT NULL DEFAULT now()
);
```

Statements: `INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s) RETURNING id, title, due_date`; `SELECT id, title, due_date FROM tasks ORDER BY seq`. Always parameterized (bandit, injection).

Environment: `DATABASE_URL` (example `postgresql://<host>:5432/<db>`, credentials injected by the platform), or the `PG*` variables; documented in `docs/env-vars.md`.
