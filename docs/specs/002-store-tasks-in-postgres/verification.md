# Verification — 002 Store tasks in Postgres

**Commit:** 01cf422 · **Base:** 94da998 · **Trace:** 6/6 criteria named by tests (`tests/test_tasks_postgres.py`)

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-002.1 | met | `tests/test_tasks_postgres.py::test_ac_002_1_task_survives_restart` | `src/taskboard45_api/tasks/postgres.py:86` (add, one `INSERT ... RETURNING`), `:98` (list) | First store closed, a new `PostgresTaskStore` on the same database lists the task with the same `id`, `title`, `due_date` (design's restart seam). |
| AC-002.2 | met | `tests/test_tasks_postgres.py::test_ac_002_2_two_instances_same_list_and_order` | `src/taskboard45_api/tasks/postgres.py:101` (`ORDER BY seq`), `:21` (hidden identity column) | Creates through both stores; asserts both lists equal `[a, b]` in creation order. |
| AC-002.3 | not met | `tests/test_tasks_postgres.py::test_ac_002_3_unreachable_database_answers_503`, `::test_ac_002_3_slow_database_answers_503_after_statement_timeout` | `src/taskboard45_api/tasks/postgres.py:73` (OperationalError/InterfaceError -> `StorageUnavailable`), `:51-52` (connect 2 s, statement 3000 ms), `src/taskboard45_api/tasks/router.py:20-22,29,39` (exact `503` body), `src/taskboard45_api/main.py:60-69` (probes do not touch the DB) | DEFERRED LOOSER: the slow-database timing bound was widened from `elapsed < 5.0` to `elapsed < 6.0` (test line 131) after a 5.05 s run. The binding system contract requires the API to answer `503` "well inside the web UI's 5 seconds"; the test now accepts a `503` that arrives after the web UI has already timed out, and the observed 5.05 s points at a real gap (3 s statement timeout plus something else) rather than noise. The 503 body and probe assertions are correct. |
| AC-002.4 | met | `tests/test_tasks_postgres.py::test_ac_002_4_failed_create_leaves_no_task` | `src/taskboard45_api/tasks/postgres.py:88-93` (single transaction in `pool.connection()`, never committed on failure), `src/taskboard45_api/tasks/router.py:29-30` | The INSERT is proven in flight (blocked on a lock, seen in `pg_stat_activity`) before the cut; asserts `503` + exact body, then after restore `"lost"` absent and list `== ["kept"]`. |
| AC-002.5 | met | `tests/test_tasks_postgres.py::test_ac_002_5_empty_database_lists_empty_array` | `src/taskboard45_api/tasks/postgres.py:98-102`, `:76-80` (table created lazily) | Fresh database, asserts `200` and `[]`. |
| AC-002.6 | met | `tests/test_tasks_postgres.py::test_ac_002_6_exact_keys_trimmed_title_oldest_first`, `::test_ac_002_6_invalid_title_is_422_and_stores_nothing` (5 cases), `::test_ac_002_6_invalid_due_date_is_422_and_stores_nothing` (3 cases) | `src/taskboard45_api/tasks/models.py:9-12,17-29` (validation, unchanged), `src/taskboard45_api/tasks/router.py:25-28` (validation before store), `src/taskboard45_api/tasks/postgres.py:96,102` (only `id`, `title`, `due_date`) | Exact key sets, trimmed title, `null` due date, unknown field ignored, oldest first; every listed invalid title/due_date case gives `422` with `loc[-1]` naming the field and an empty list afterwards. |

## Non-goals

The spec lists no non-goals of its own; the system non-goal (no migration of in-memory tasks) is respected: no migration code. No template-owned layout touched (API-only repo). ✔

## Deviations from the plan

- `contract/001-persistent-tasks-in-postgres-with-web-ui.json`: in no task's `files`; written by `/component:spec --from-plan`, read by the contract check. Acceptable.
- `docs/adr/001-postgres-task-storage.md`, `docs/adr/README.md`: in no task's `files`; the ADR design.md asked for. Acceptable.
- `docs/backlog.md`, `docs/specs/001-create-and-list-tasks-in-memory/spec.md`: generated index and AC-001.4 struck as superseded by AC-002.5 (the spec says "replaces AC-001.4"). Acceptable.
- `tests/test_tasks_postgres.py`: the acceptance tests (test phase, not a plan task). Acceptable.
- `src/taskboard45_api/tasks/postgres.py:48` adds `reconnect_timeout=1.0` to the pool, not in design.md; supports the contract's "next request succeeds without a restart". Acceptable.
- All tasks t1-t3 are `done: true`. No `ux.md` (service).

## Contract

Matches `design.md`: `201`/`200` shapes unchanged, `422` native body, `503` exactly `{"detail": "Task storage unavailable"}`, `/health` and `/ready` independent of the database. The contract check runs against the in-memory store via the `contract_send` override in `tests/conftest.py`. The timing promise ("well inside the web UI's 5 seconds") is not held by the acceptance test (see AC-002.3).

## Deferred test approvals

| File | Rule | Reason | Looser |
|---|---|---|---|
| `tests/test_tasks_postgres.py` | answer | `pg_stat_clear_snapshot()` before each poll in AC-002.4, so the poll can see the blocked INSERT | no: it makes the fixture actually reach the asserted behaviour; every assertion unchanged |
| `tests/test_tasks_postgres.py` | answer | AC-002.3 timing limit loosened from 5 s to 6 s (flaky 5.05 s) | yes: looser comparison; 6 s exceeds the contract's 5 s web UI budget -> AC-002.3 not met (DEFERRED LOOSER) |

**Result:** fail
