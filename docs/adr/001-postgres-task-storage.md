# ADR-001: Postgres task storage

**Status:** Proposed (2026-12-13)

## Context

Spec 002 moves task storage from memory to Postgres so tasks survive restarts. The system's gitops already wires `uses: postgres` for this component. Tests must run without Docker and without changing the platform-owned `ci.yml`.

## Decision

Tasks persist in Postgres via psycopg 3 + psycopg-pool; the service creates its table itself (no Alembic) until a schema change needs migrations

## Consequences

Easier: no migration tooling to run at deploy time; a single table is created at startup (or on first request if the database is down). Harder: the first schema change needs Alembic (use the migrations agent). The in-memory `TaskStore` stays as a test double, and tests start a throwaway Postgres via `pytest-postgresql`. See `docs/specs/002-store-tasks-in-postgres/design.md`.
