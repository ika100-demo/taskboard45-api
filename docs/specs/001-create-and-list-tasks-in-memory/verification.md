# Verification — 001 Create and list tasks in memory

**Result:** pass
**Commit:** b8d2db2 · **Base:** 621667e · **Trace:** 6/6 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks.py::test_ac_001_1_create_task_with_due_date`, `tests/test_smoke_tasks.py::test_smoke_create_task` | `src/taskboard45_api/tasks/router.py:17`, `src/taskboard45_api/tasks/store.py:15`, `src/taskboard45_api/main.py:27` | asserts 201, non-empty string `id`, exact `title` and `due_date` |
| AC-001.2 | met | `tests/test_tasks.py::test_ac_001_2_due_date_optional` | `src/taskboard45_api/tasks/models.py:19`, `src/taskboard45_api/tasks/models.py:25` | both the omitted and the explicit `null` case assert 201 and `due_date` null |
| AC-001.3 | met | `tests/test_tasks.py::test_ac_001_3_list_in_creation_order`, `tests/test_smoke_tasks.py::test_smoke_list_tasks_order` | `src/taskboard45_api/tasks/router.py:24`, `src/taskboard45_api/tasks/store.py:21` | equality against `[a.json(), b.json()]` checks fields and order; the read-only smoke check (`test_smoke_list_tasks_readonly`) only checks 200 and a list, which is enough for its staging and prod purpose |
| AC-001.4 | met | `tests/test_tasks.py::test_ac_001_4_empty_list` | `src/taskboard45_api/tasks/store.py:13`, `src/taskboard45_api/tasks/router.py:24` | a fresh store per test (design's dependency-override seam) stands for "since start" |
| AC-001.5 | met | `tests/test_tasks.py::test_ac_001_5_invalid_title` (missing, not-string, empty, whitespace, too-long) | `src/taskboard45_api/tasks/models.py:9` | asserts 422, `loc[-1] == "title"` and an empty list afterwards; boundary 200 accepted in `tests/test_tasks_models_unit.py::test_max_length_title_accepted` |
| AC-001.6 | met | `tests/test_tasks.py::test_ac_001_6_invalid_due_date` (`tomorrow`, `2027-02-30`, `2027-01-15T10:00:00`) | `src/taskboard45_api/tasks/models.py:21` | asserts 422, `loc[-1] == "due_date"` and an empty list afterwards |

## Non-goals

No persistence, update, delete, get-by-id, paging, filtering, sorting, auth or time-zone code was added. The health, ready, ping and metrics endpoints are unchanged (`main.py` gains only the import and `include_router`). ✔

## Deviations from the plan

- `tests/test_tasks.py` and `tests/test_smoke_tasks.py` are in no task's `files`: they are the acceptance tests written and reviewed before the tasks (commits 32bdf4c, 3f6dc42). Acceptable.
- `src/taskboard45_api/tasks/models.py:19-29`: `due_date` is `date | None` with a `mode="before"` validator (regex `^\d{4}-\d{2}-\d{2}$`, strings only) instead of the design's `Field(strict=True)`. Behaviour is the same for every contract case (datetimes, timestamps, non-strings and impossible dates are rejected with `loc` ending in `due_date`, per `tests/test_tasks_models_unit.py::test_invalid_payload_rejected`); only the error `type` becomes `value_error` for the regex cases, and the design says tests assert `loc`, not `type`. Acceptable; design.md could be updated to match.
- `router.py` uses an `Annotated[TaskStore, Depends(get_task_store)]` alias instead of a default-argument `Depends`; same behaviour. Acceptable.
- All tasks have `done: true`. No `ux.md` (service).

## Contract

Matches `design.md` (status codes, body shape, native 422 with `loc`, creation order, ignored unknown fields), apart from the `due_date` validation mechanism noted above. No `contract/` copy applies to this spec. ✔

## Mutation check (report only)

8 of 13 mutants of the changed code were caught by the acceptance tests (62 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard45_api/tasks/models.py:27 and → or`
- `src/taskboard45_api/tasks/models.py:11 True → False`
- `src/taskboard45_api/tasks/models.py:11 True → False`
- `src/taskboard45_api/tasks/models.py:11 1 → 2`
- `src/taskboard45_api/tasks/store.py:34 return value → None`
