# Design

## Context

See proposal.md for why. Today `create_engine_and_session_factory` returns a sync
engine and `sessionmaker[Session]`. `get_session` is a sync generator.
`Settings.database_url` is `postgresql+psycopg://` and appends `?sslmode=` when
`POSTGRES_SSLMODE` is set. Notes, users, and auth SQL repositories call that
session directly. Writing services call `commit()` and `rollback()`. Handlers
are already `async def` and call the services without `await`.

Prod uses Supavisor in transaction mode (roadmap T1.2). Migrations use the
same settings URL with `NullPool`. API tests use `TestClient` plus
pytest-postgresql, one database per test. Schema load uses a sync psycopg
engine. `create_tables` and `delete_tables` have no callers. No ORM
relationship is mapped. `echo=True` stays.

## Goals / Non-Goals

**Goals:**

- One async engine and one `AsyncSession` per request.
- Writes go through one `async with session.begin()`.
- Pool, timeout, TLS, and statement-cache settings match the async-database spec.
- Alembic online runs on an async engine without nesting event loops.
- Existing API tests stay green on `httpx2.AsyncClient`.

**Non-Goals:**

- See proposal.md. Also: do not add a second database URL for migrations, and
  do not change the pytest-postgresql schema loader to asyncpg.

## Decisions

### Driver is asyncpg

`database_url` becomes `postgresql+asyncpg://` with no query string.
`psycopg` stays for the test schema loader only.

Alternative: psycopg async on the same URL. It already accepts `sslmode` and
`prepare_threshold=0`. Rejected because T2.1 names asyncpg, and the pooler
constraint is handled by the cache setting below.

### Connect arguments

Build them next to the engine, not inside the URL.

- Prepared-statement cache size 0 on both the SQLAlchemy asyncpg argument
  (`prepared_statement_cache_size`) and asyncpg's own `statement_cache_size`.
- `server_settings["statement_timeout"] = "5000"`.
- TLS only when `postgres_sslmode` is set. `require` means encrypt without
  certificate verification, matching today's psycopg `sslmode=require`: an
  `SSLContext` with `check_hostname = False` and `verify_mode = CERT_NONE`.
  Do not pass the string `"require"` through; asyncpg does not treat it as
  libpq `sslmode`.
- Pool: `pool_size=5`, `max_overflow=5`, `pool_pre_ping=True`,
  `pool_recycle=300`, `echo=True`.

Alembic's engine gets the same connect arguments and `poolclass=NullPool`.

### Session and transaction

`get_session` is an async generator:

```python
async with session_factory() as session:
    yield session
```

The lifespan disposes the engine on shutdown (`await engine.dispose()`).

A writing service opens the transaction before any repository call:

```python
async with self.session.begin():
    return await write()
```

Exit without an exception commits. An exception rolls back. Repositories
`await` `execute` / `scalars` / `get`, then `flush` when they need the key.
They do not commit. Reads do not call `begin()`. One session is not passed to
`asyncio.gather`.

Unused `create_tables` and `delete_tables` are deleted.

### Alembic from a running loop

`env.py` runs the async upgrade with `asyncio.run`. Dev startup already calls
`alembic.command.check` from the async lifespan. `asyncio.run` fails if that
call stays on the running loop. The lifespan invokes `check` through
`asyncio.to_thread`. The CLI (`uv run alembic`) has no running loop and calls
`asyncio.run` directly.

### Tests

`pytest-asyncio` with `asyncio_mode = auto`.

The pytest-postgresql load hook stays a sync `create_all` on
`postgresql+psycopg`. The test session opens `postgresql+asyncpg` to that same
host, port, and database name, with `NullPool`.

API fixtures yield one `AsyncSession` and override `get_session` with an async
generator. HTTP calls use `httpx2.AsyncClient` and `ASGITransport`. Cookie
assertions stay on that client.

Unit-test fakes implement `begin()` as an async context manager that records
`commit` or `rollback`. Fake repository methods are coroutines. Those tests
open no database.

Concurrency and timeout tests use the application engine factory against the
pytest database. The timeout test may take about 5 seconds.

Before/after HTTP timings are manual. The implementer may add `GET /debug/slow`
only in the working tree, measure `HEAD /` beside five parallel sleeps, write
the numbers into `decision-log.md`, and delete the route before the commit.
The shipped app answers `GET /debug/slow` with 404.

### ADR

`docs/adr/0001-async-sqlalchemy.md` records the driver, the cache disable, the
TLS mapping, and the pool of 5 + 5. No ADR directory exists yet.

## Risks / Trade-offs

- [Supavisor rejects prepared statements] → both statement-cache settings are 0.
- [asyncpg TLS is stricter than libpq `require`] → `require` maps to TLS
  without certificate checks, same as today.
- [10 connections times Render instances can pass the Supabase cap] → pool is
  5 + 5 for the current single instance. Raising it is a later change.
- [`asyncio.run` inside the lifespan] → `alembic check` goes through
  `asyncio.to_thread`.
- [Timeout test adds ~5s] → one test, not a per-request cost.
- [Shared `AsyncSession`] → one session per request; tests do not gather on one
  session.

## Migration Plan

No schema revision and no data move. Deploy is the usual Render release.
Rollback is reverting the commit. `make migrate-local` and
`make migrate-supabase` stay the commands; only the driver behind them changes.
If Supabase rejects the first prod connection, the cache and TLS settings
above are the first place to look. No new env var.
