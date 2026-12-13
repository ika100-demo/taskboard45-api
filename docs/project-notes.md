# Project notes

- **Test database:** the devbox package `postgresql@16` (provides `pg_ctl`) and `pytest-postgresql` start a throwaway Postgres for tests; no Docker.
- **Schema:** the service creates its `tasks` table itself (`CREATE TABLE IF NOT EXISTS`, serialized by an advisory lock); there is no Alembic until a schema change needs a real migration.
