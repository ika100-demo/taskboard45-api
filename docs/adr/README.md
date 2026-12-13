# Architecture decision records

| ADR | Decision |
|---|---|
| [001](001-postgres-task-storage.md) | Tasks persist in Postgres via psycopg 3 + psycopg-pool; the service creates its table itself (no Alembic) until a schema change needs migrations |
