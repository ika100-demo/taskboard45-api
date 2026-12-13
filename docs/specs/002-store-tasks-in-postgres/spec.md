---
spec_id: 002-store-tasks-in-postgres
title: Store tasks in Postgres
status: done
priority: P1
shape: service-python
parent: ika100-demo/taskboard45-gitops:001-persistent-tasks-in-postgres-with-web-ui
---

# 002 — Store tasks in Postgres

## Problem

The Task API of taskboard45 keeps tasks in the memory of one running instance: every restart or redeploy loses all tasks, and two instances would each show a different list. The web site is still an empty template, so people can only reach tasks by calling the API directly. Until tasks survive a deploy and people can see and add them in a browser, taskboard45 is not usable as a task board.

## System context

Slice of the system plan `001-persistent-tasks-in-postgres-with-web-ui` in `ika100-demo/taskboard45-gitops` for `taskboard45-api` (service-python). The system criteria and the contract below are binding: every criterion of this spec implements one of them and names it: `(system AC-<NNN>.<n>)`.

### System criteria

- **AC-001.1** Given a task was created with `POST /tasks` `{"title": "Buy milk", "due_date": "2027-01-15"}`, when every instance of the Task API is restarted or replaced by a redeploy, then `GET /tasks` still returns that task with the same `id`, `title` and `due_date`.
- **AC-001.2** Given the task database is unreachable, when a client sends `POST /tasks` with a valid body or `GET /tasks`, then the response is `503` with the JSON body `{"detail": "Task storage unavailable"}`, and once the database is reachable again no task from the failed create appears in `GET /tasks`.
- **AC-001.3** Given the Task API stores tasks in the database, when a client creates and lists tasks, then the request and response shapes, the `201`/`200` status codes, the oldest-first order and the `422` validation of `title` (1 to 200 characters after trimming) and `due_date` (`YYYY-MM-DD` or `null`) are unchanged from the in-memory version. (guard)

### Contract

Provider: `taskboard45-api`, reached in the cluster at `http://taskboard45-api` (the web UI reads it from `API_URL`).
Consumer: `taskboard45-web`, server-side only. No authentication (A9). All bodies are JSON (`Content-Type: application/json`).

Task object:

| Field | Type | Notes |
|---|---|---|
| `id` | string | server-assigned, opaque, non-empty, unique; never chosen by the client |
| `title` | string | 1 to 200 characters, stored trimmed |
| `due_date` | string or `null` | calendar date `YYYY-MM-DD`; past dates accepted |

### `GET /tasks`

- `200` with a JSON array of task objects, every task, oldest created first (no paging). `[]` when there is none.
- `503` with `{"detail": "Task storage unavailable"}` when the database is unreachable or does not answer in time.

### `POST /tasks`

Request: `{"title": "<string>", "due_date": "<YYYY-MM-DD>" | null}`; `due_date` may be left out (same as `null`); unknown
fields are ignored.

- `201` with the created task object (title trimmed).
- `422` with FastAPI's native validation body (see Errors) when `title` or `due_date` breaks a rule; nothing is stored.
- `503` with `{"detail": "Task storage unavailable"}` when the database is unreachable or does not answer in time; nothing is
  stored (the create is one transaction, rolled back or never committed).

The web UI sends `due_date` as the value of a date input (`YYYY-MM-DD`) or `null` when the input is empty (A4).

### Rules

```yaml
rules:
  - id: title-required
    endpoint: POST /tasks
    field: title
    kind: required
    value: true
    code: missing
    provider: taskboard45-api
    consumers: [taskboard45-web]
  - id: title-min
    endpoint: POST /tasks
    field: title
    kind: min_length
    value: 1
    code: string_too_short
    provider: taskboard45-api
    consumers: [taskboard45-web]
  - id: title-max
    endpoint: POST /tasks
    field: title
    kind: max_length
    value: 200
    code: string_too_long
    provider: taskboard45-api
    consumers: [taskboard45-web]
```

Lengths count characters after trimming leading and trailing whitespace on both sides: a whitespace-only title breaks
`title-min`. A `title` that is not a string is answered `422` with type `string_type`. `due_date` must be `null`, absent or a
real calendar date written `YYYY-MM-DD` (`"tomorrow"`, `"2027-02-30"` and `"2027-01-15T10:00:00"` are `422` naming
`due_date`); the web UI cannot send a malformed date because it uses a date input, so this rule has no consumer.

### Errors

`service-python` provider:

```yaml
errors:
  status: 422
  body: {list: detail, field: loc, rule: type, message: msg}
  unlisted: {message: "The task could not be saved. Please try again."}
  shown: {taskboard45-web: fixed}
```

A `422` is FastAPI's native body: `detail` is a list of entries with `loc` (for example `["body", "title"]`), `type` (the rule
code above) and `msg`. The web UI maps an entry whose `loc` ends in `title` to its fixed text "Title must be 1 to 200
characters" at the title field (A5).

Storage failure is the one other listed error: `503` with exactly `{"detail": "Task storage unavailable"}` (A6). The web UI
treats it like any unlisted response.

Unlisted responses (any other status, a `422` not naming `title`, a body that is not JSON or not the documented shape, a
connection error or a timeout): on `GET /tasks` the start page shows "Tasks could not be loaded. Please try again later."
instead of the list; on `POST /tasks` the form shows "The task could not be saved. Please try again." and keeps the entered
values. The web UI logs the status and call through its logger; it never retries a `POST /tasks` by itself, so a create is
never sent twice.

### Timeouts

- Web UI to Task API, `GET /tasks`: 5 seconds per call, no retry; on timeout or connection error the page shows the load
  failure text.
- Web UI to Task API, `POST /tasks`: 5 seconds per call, no retry; on timeout or connection error the form shows the save
  failure text and keeps its values.
- Task API to Postgres: connect timeout 2 seconds, statement timeout 3 seconds, so the API answers `503` well inside the web
  UI's 5 seconds. A pooled connection that fails is dropped and the next request connects anew; once the database is back
  the next request succeeds without a restart.
- When Postgres is down the Task API keeps running and stays ready (`/health`, `/ready` answer `200`), so clients get the
  contract's `503` body rather than a gateway error.

### Contract rules

Copy: `contract/001-persistent-tasks-in-postgres-with-web-ui.json`, from plan `001-persistent-tasks-in-postgres-with-web-ui` at `ika100-demo/taskboard45-gitops@fef997e`. The repo's contract check reads it.

| Rule | Endpoint | Field | Kind | Value | Status | Code | Role |
|---|---|---|---|---|---|---|---|
| title-max | POST /tasks | title | max_length | 200 | 422 | string_too_long | provider |
| title-min | POST /tasks | title | min_length | 1 | 422 | string_too_short | provider |
| title-required | POST /tasks | title | required | True | 422 | missing | provider |

Errors: status 422; body `detail[]` of objects with `loc`, `type`, `msg`; the message shown: the provider's message at the field; responses the contract does not list: show "The task could not be saved. Please try again.".

### Provided by the system

The gitops part of this plan wires these for this repo; rely on them, do not ask for them again:

- resource `postgres`: env `DATABASE_URL`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`

### Notes for this repo

Connection from DATABASE_URL (and the PG* variables) that the platform injects through `uses: postgres`; the service
creates its table itself at startup, idempotently. Oldest-first needs a server-side insertion order column that is
never exposed. Readiness must not depend on the database, so that a client gets the contract's 503 body instead of a
gateway error while the database is down. No migration of in-memory tasks (system non-goal).

## Stories

<!-- As a <persona>, I want <goal>, so that <benefit>. -->

## Acceptance criteria

- **AC-002.1** Given a task was created with `POST /tasks` `{"title": "Buy milk", "due_date": "2027-01-15"}`, when the service process is stopped and a new one is started against the same database (`DATABASE_URL`), then `GET /tasks` answers `200` with that task, with the same `id`, `title` and `due_date` (system AC-001.1)
- **AC-002.2** Given two instances of the service use the same database, when a task is created through one of them, then `GET /tasks` on the other returns it, and both return the same list in the same order (system AC-001.1)
- **AC-002.3** Given the database is unreachable or does not answer within its timeout (connect 2 s, statement 3 s), when a client sends `POST /tasks` with a valid body or `GET /tasks`, then the response is `503` with exactly the JSON body `{"detail": "Task storage unavailable"}`, and `/health` and `/ready` still answer `200` (system AC-001.2)
- **AC-002.4** Given a `POST /tasks` with a valid body was answered `503` because the database became unreachable during the create, when the database is reachable again, then `GET /tasks` does not contain a task with that title (system AC-001.2)
- **AC-002.5** Given the database holds no task, when a client sends `GET /tasks`, then the response is `200` with the empty JSON array `[]` (system AC-001.3) (replaces AC-001.4)
- **AC-002.6** Given the service stores tasks in the database, when a client creates and lists tasks, then the `201` create response and the `200` list hold exactly `id`, `title` (trimmed) and `due_date` (`YYYY-MM-DD` or `null`), the list is oldest first, and a `POST /tasks` whose `title` is missing, not a string, empty or whitespace-only after trimming or longer than 200 characters, or whose `due_date` is not a `YYYY-MM-DD` calendar date or `null`, is answered `422` with FastAPI's native body naming the field and stores nothing (system AC-001.3)

## Non-goals

## Assumptions

<!-- Spec 149: decisions taken by default, approved with the spec. One bullet each: - **A1** <the decision> (other option: <…>; affects AC-…). A revised one is struck through (~~…~~), never deleted. -->

## Open questions

<!-- Only what may not be decided by default (spec 149): security or access, money, destroying or migrating data, or a request too ambiguous to build. Approval is refused while any is open. Strike answered ones (~~…~~) and fold the answer into the criteria. -->

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-13 created from the system plan, with its criteria (spec 147)
- 2026-12-13 approved
- 2026-12-13 building
- 2026-12-13 done
