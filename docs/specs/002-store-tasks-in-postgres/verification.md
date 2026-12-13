# Verification — 002 Store tasks in Postgres

RESULT: pass

**Result:** pass
**Commit:** 8fd509e · **Base:** 94da998 · **Trace:** 6/6 criteria named by tests (`tests/test_tasks_postgres.py`)

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-002.1 | met | `tests/test_tasks_postgres.py::test_ac_002_1_task_survives_restart` | `src/taskboard45_api/tasks/postgres.py:86-96` (add, one `INSERT ... RETURNING`), `:98-102` (list) | First store closed; a new `PostgresTaskStore` on the same database lists exactly that task with the same `id`, `title`, `due_date`. |
| AC-002.2 | met | `tests/test_tasks_postgres.py::test_ac_002_2_two_instances_same_list_and_order` | `src/taskboard45_api/tasks/postgres.py:101` (`ORDER BY seq`), `:21` (hidden identity column) | Creates through both stores; asserts both lists equal `[a, b]` in creation order. |
| AC-002.3 | met | `tests/test_tasks_postgres.py::test_ac_002_3_unreachable_database_answers_503`, `::test_ac_002_3_slow_database_answers_503_after_statement_timeout` | `src/taskboard45_api/tasks/postgres.py:35-37,44,52` (connect 2 s, statement 2000 ms, pool checkout 1.5 s), `:73-74` (OperationalError/InterfaceError -> `StorageUnavailable`), `src/taskboard45_api/tasks/router.py:20-22,29-30,39-40` (exact `503` body), `src/taskboard45_api/main.py:60,66` (probes do not touch the DB) | Timing bound restored to `2.0 <= elapsed < 5.0` (commit 0a0ae09), identical to the reviewed red test. Exact body and `/health`/`/ready` `200` asserted in both outage and slow cases. Note: spec text (AC-002.3 and contract "Timeouts") still says "statement 3 s"; the code uses 2 s (design.md updated, decision of the system ship). The observable behaviour (503 with the exact body, well inside the web UI's 5 s) is met; amend the spec wording (`/component:spec --amend 002`). |
| AC-002.4 | met | `tests/test_tasks_postgres.py::test_ac_002_4_failed_create_leaves_no_task` | `src/taskboard45_api/tasks/postgres.py:88-93` (single transaction in `pool.connection()`, never committed on failure), `src/taskboard45_api/tasks/router.py:27-30` | The INSERT is proven in flight (blocked on a lock, seen in `pg_stat_activity`) before the cut; asserts `503` + exact body, then after restore `"lost"` absent and list `== ["kept"]`. |
| AC-002.5 | met | `tests/test_tasks_postgres.py::test_ac_002_5_empty_database_lists_empty_array` | `src/taskboard45_api/tasks/postgres.py:76-84` (table created lazily), `:98-102` | Fresh database, asserts `200` and `[]`. |
| AC-002.6 | met | `tests/test_tasks_postgres.py::test_ac_002_6_exact_keys_trimmed_title_oldest_first`, `::test_ac_002_6_invalid_title_is_422_and_stores_nothing` (5 cases), `::test_ac_002_6_invalid_due_date_is_422_and_stores_nothing` (3 cases) | `src/taskboard45_api/tasks/router.py:25-28` (validation before store; models unchanged), `src/taskboard45_api/tasks/postgres.py:96,102` (only `id`, `title`, `due_date`) | Exact key sets, trimmed title, `null` due date, unknown field ignored, oldest first; every listed invalid title/due_date case gives `422` with `loc[-1]` naming the field and an empty list afterwards. |

## Non-goals

The spec lists no non-goals of its own; the system non-goal (no migration of in-memory tasks) is respected: no migration code. No template-owned layout touched (API-only repo). ✔

## Deviations from the plan

- `contract/001-persistent-tasks-in-postgres-with-web-ui.json`: in no task's `files`; written by `/component:spec --from-plan`, read by the contract check. Acceptable.
- `docs/adr/001-postgres-task-storage.md`, `docs/adr/README.md`: in no task's `files`; the ADR design.md asked for. Acceptable.
- `docs/backlog.md`, `docs/specs/001-create-and-list-tasks-in-memory/spec.md`: generated index and AC-001.4 struck as superseded by AC-002.5 (the spec says "replaces AC-001.4"). Acceptable.
- `tests/test_tasks_postgres.py`: the acceptance tests (test phase, not a plan task). Acceptable.
- `src/taskboard45_api/tasks/postgres.py:48` adds `reconnect_timeout=1.0` to the pool, not in design.md; supports the contract's "next request succeeds without a restart". Acceptable.
- Timeouts: statement 2 s / pool checkout 1.5 s (design.md, docs/env-vars.md) vs. spec contract "statement 3 s". Acceptable: stricter, keeps the 503 inside the web UI's 5 s; spec wording to be amended.
- All tasks t1-t3 are `done: true`. No `ux.md` (service).

## Contract

Matches `design.md`: `201`/`200` shapes unchanged, `422` native body, `503` exactly `{"detail": "Task storage unavailable"}`, `/health` and `/ready` independent of the database. The contract check runs against the in-memory store via the `contract_send` override in `tests/conftest.py`. Only difference to `spec.md`: statement timeout 2 s instead of 3 s (see above).

## Deferred test approvals

| File | Rule | Reason | Looser |
|---|---|---|---|
| `tests/test_tasks_postgres.py` | assertions kept | re-apply `pg_stat_clear_snapshot()` before each poll in AC-002.4 (pg_stat_activity is snapshot-cached inside the open transaction) | no: it makes the fixture actually reach the asserted behaviour; every assertion unchanged, and the rest of the file is identical to the reviewed test commit 2068ba1 |

## Mutation check (report only)

13 of 20 mutants tested in 89 s (time budget of 90 s, `--budget`); the score covers the tested ones.

5 of 13 mutants of the changed code were caught by the acceptance tests (38 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard45_api/main.py:34 or → and`
- `src/taskboard45_api/tasks/postgres.py:18 4545002 → 4545003`
- `src/taskboard45_api/tasks/postgres.py:116 return value → None`
- `src/taskboard45_api/tasks/postgres.py:35 2 → 3`
- `src/taskboard45_api/tasks/postgres.py:38 5 → 6`
- `src/taskboard45_api/tasks/postgres.py:42 1 → 2`
- `src/taskboard45_api/tasks/postgres.py:45 False → True`
- `src/taskboard45_api/tasks/postgres.py:65 True → False`
