# Proposal

## Why

Notes, auth, and user handlers are `async def`, but every repository call uses a
synchronous SQLAlchemy `Session` and psycopg. That call blocks the process
event loop, so one slow query stalls every other request, including liveness.

## What Changes

- Switch application database access from `create_engine` / `Session` to
  `create_async_engine` / `AsyncSession` with the asyncpg driver.
- Make repository and service methods that touch the database coroutines.
  A writing use case still commits once, through one `async with session.begin()`.
- Configure the engine pool, `pool_pre_ping`, `pool_recycle`, a 5 second
  `statement_timeout`, and a disabled prepared-statement cache so Supavisor
  transaction mode keeps working.
- Run Alembic online migrations on an async engine with `NullPool`.
- Run API tests through `httpx2.AsyncClient` and `ASGITransport` under
  pytest-asyncio. Keep one fresh database per test.
- Prove a `pg_sleep` on one session does not delay an independent query, record
  the before/after timings, and ship no debug route.
- Record the driver, the cache disable, the TLS mapping, and the pool of 5 + 5
  in this change's decision log.

No HTTP path, status code, or response body changes. No schema revision.

## Capabilities

### New Capabilities

- `async-database`: Async engine, session dependency, pool and timeout, Alembic
  online runner, and the rule that one query does not block another.

### Modified Capabilities

- `feature-use-cases`: Repository and service methods that touch storage become
  coroutines. The single write transaction is `async with session.begin()`.
  A fake repository still needs no database connection.

## Impact

- Backend only: `backend/src/app/core/db.py`, `backend/src/app/core/settings.py`,
  `backend/alembic/env.py`, notes/auth/users repositories, services, dependencies,
  and routers, plus `backend/tests/`.
- Dependencies: add `asyncpg` and `pytest-asyncio`. Keep `psycopg`, because
  pytest-postgresql still loads schema through it.
- `backend/uv.lock` updates with those packages.
- Frontend, OpenAPI shapes, and Render/Supabase env names stay as they are.
- Parent task: roadmap T2.1. Depends on archived `t03-feature-modules`. Prod
  already uses Supavisor transaction mode (roadmap T1.2).

## Scope

- Execution mode: `standard`. The owner asked for standard. HTTP paths, status
  codes, auth rules, and the schema do not change. The work is a driver and
  session swap inside the existing router → service → repository layers, checked
  by the current tests plus one concurrency test.
- Parent: roadmap T2.1. Prerequisite: P0 feature modules. Related: T1.2
  Supavisor transaction mode.
- Human approval of this plan and mode: yes, standard, 2026-12-10. The owner wrote: «одобрение на standart я даю».

## Non-goals

- A generic `Repository[ModelT]` base. Feature `Protocol`s stay.
- Renaming notes to pages, page trees, blocks, or new HTTP routes.
- A permanent `GET /debug/slow`, `GET /health`, or `GET /info`.
- Changing `echo=True` on the engine, CI so that it runs pytest, or the
  pytest-postgresql "one database per test" isolation.
- A schema migration. Alembic only changes how it connects.

## Risks

- Supavisor transaction mode rejects named prepared statements. asyncpg must
  disable its statement cache, or staging and prod queries fail. The direct
  migration connection is unchanged in role: Alembic still uses `NullPool` and
  the same settings URL.
- `postgres_sslmode=require` is a query parameter psycopg understands. asyncpg
  does not. SSL has to be a connect argument, or Supabase connections fail.
- An `AsyncSession` used by two tasks at once raises errors. One request gets
  one session.
- ORM lazy loads are absent today. A later relationship without an explicit
  load option raises `MissingGreenlet`.
- The suite is red if only part of the session type changes. Task 2 converts
  the call sites and the test fixtures in one step.
