---
spec_id: 001-create-and-list-tasks-in-memory
title: Create and list tasks in memory
status: done
priority: P1
shape: service-python
---

# 001 — Create and list tasks in memory

## Problem

The Task API so far answers only health checks and its API docs: a client cannot record a task or see the tasks recorded so far. Without these two operations there is nothing for a task board to show. A first in-memory version lets clients build against the real task shape (a title and an optional due date) now, before storage is decided.

## Stories

As a client of the Task API, I want to create a task with a title and, if I know it, a due date, so that the task is recorded.

As a client of the Task API, I want to list all recorded tasks, so that I can show them on a board.

## Acceptance criteria

- **AC-001.1** Given the service is running, when a client sends `POST /tasks` with `{"title": "Buy milk", "due_date": "2027-01-15"}`, then the response is `201` with a JSON body holding a server-assigned non-empty string `id`, `"title": "Buy milk"` and `"due_date": "2027-01-15"`. (smoke)
- **AC-001.2** Given the service is running, when a client sends `POST /tasks` with only `{"title": "Buy milk"}`, then the response is `201` and the body holds `"due_date": null`; sending `"due_date": null` explicitly gives the same result.
- **AC-001.3** Given two tasks were created one after the other, when a client sends `GET /tasks`, then the response is `200` with a JSON array that contains both tasks, each with `id`, `title` and `due_date` equal to what their create response returned, the earlier-created one first. (smoke)
- ~~**AC-001.4**~~ superseded by AC-002.5 on 2026-12-13: Given no task has been created since the service started, when a client sends `GET /tasks`, then the response is `200` with the empty JSON array `[]`.
- **AC-001.5** Given the service is running, when a client sends `POST /tasks` whose `title` is missing, not a string, empty, only whitespace, or longer than 200 characters, then the response is `422` naming the `title` field, and a following `GET /tasks` does not contain a new task.
- **AC-001.6** Given the service is running, when a client sends `POST /tasks` with a `due_date` that is not a calendar date in the form `YYYY-MM-DD` (for example `"tomorrow"`, `"2027-02-30"` or `"2027-01-15T10:00:00"`), then the response is `422` naming the `due_date` field, and a following `GET /tasks` does not contain a new task.

## Non-goals

- Keeping tasks across a restart, or sharing them between several running instances (tasks live in the memory of one instance).
- Updating, completing or deleting tasks; fetching a single task by id.
- Paging, filtering or sorting the list.
- Users, authentication and per-user task lists.
- Due times and time zones (a due date is a calendar date only).

## Assumptions

- **A1** The endpoints are `POST /tasks` and `GET /tasks`, without a version prefix (other option: `/v1/tasks`; affects AC-001.1–AC-001.6).
- **A2** The task id is a server-assigned, unique, opaque string (such as a UUID); clients cannot choose it (other option: sequential integers; affects AC-001.1, AC-001.3).
- **A3** A task holds exactly `id`, `title` and `due_date`; no creation timestamp or status field is exposed (other option: add `created_at`; affects AC-001.1, AC-001.3).
- **A4** The title is 1 to 200 characters after trimming leading and trailing whitespace, and is stored trimmed (other option: stored as sent, or a different limit; affects AC-001.1, AC-001.5).
- **A5** A due date is an ISO 8601 calendar date `YYYY-MM-DD`; dates in the past are accepted (other option: reject past dates; affects AC-001.1, AC-001.6).
- **A6** Validation errors use the framework's native `422` error body, which names the failing field (other option: a custom error format; affects AC-001.5, AC-001.6).
- **A7** The list is returned in creation order, oldest first, and holds all tasks (other option: newest first, or sorted by due date; affects AC-001.3).
- **A8** Unknown fields in a create request are ignored, not rejected (other option: `422` on unknown fields; affects AC-001.1).

## Notes for the architect

- In-memory means per process: with more than one replica or worker, each holds its own list. Smoke tests that create a task and then list it assume they reach the same instance.

## Open questions

none

## Changelog

- 2026-12-13 created
- 2026-12-13 priority P1 proposed: P1: normal bug or feature
- 2026-12-13 approved
- 2026-12-13 building
- 2026-12-13 done
- 2026-12-13 AC-001.4 superseded by AC-002.5
