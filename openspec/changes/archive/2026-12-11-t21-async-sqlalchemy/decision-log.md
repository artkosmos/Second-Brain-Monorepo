# Decision log

## Sources

- `roadmap/ROADMAP.md` task T2.1 and `roadmap/tasks/P2/T2.1-async-sqlalchemy.md`.
- `roadmap/tasks/P1/T1.2-api-paas.md`: the app uses Supavisor in transaction
  mode; migrations use a direct connection; psycopg was to set
  `prepare_threshold=0`.
- Current code: `backend/src/app/core/db.py` builds a sync engine with
  `echo=True` and no pool options. `Settings.database_url` is
  `postgresql+psycopg://` and appends `?sslmode=` when `POSTGRES_SSLMODE` is
  set. Repositories call `Session` methods directly. Services call
  `commit()` / `rollback()`. API tests use `TestClient` and pytest-postgresql,
  one database per test. No ORM `relationship()` exists. `create_tables` and
  `delete_tables` have no callers.
- `openspec/project-patterns.md` has no patterns.
- The owner asked for roadmap T2.1 in `standard` mode on branch
  `feat/T2.1-async-sqlalchemy`.
- Human approval of the plan and `standard` mode: yes, 2026-12-10. The owner
  wrote: «одобрение на standart я даю».

## Decisions

- Change id is `t21-async-sqlalchemy`. Branch is `feat/T2.1-async-sqlalchemy`.
- Driver is asyncpg (`postgresql+asyncpg`). psycopg stays only so
  pytest-postgresql can load the schema. psycopg async was the alternative:
  it already speaks `sslmode` and `prepare_threshold=0`, but T2.1 names
  asyncpg and the pooler constraint is met by turning the statement cache off.
- `POSTGRES_SSLMODE` is passed as a connect argument, not as an `sslmode`
  query parameter. asyncpg rejects that query parameter. When `APP_ENV` is
  `prod` and `POSTGRES_SSLMODE` is `require`, `connect_args` gets
  `ssl="require"` and asyncpg verifies TLS itself. Otherwise no `ssl` key is
  added and no error is raised, including for other sslmode values.
- Application engine: `pool_size=5`, `max_overflow=5`, `pool_pre_ping=True`,
  `pool_recycle=300`, prepared-statement cache size 0, `statement_timeout`
  5000 ms. `echo=True` stays. Alembic online uses `NullPool` and does not use
  this pool.
- A writing use case awaits one `async with session.begin()`. Repositories
  flush and do not commit. Reads do not open a second transaction.
- One request gets one session. Sessions are not shared across tasks.
- No generic repository base. Feature `Protocol`s stay.
- Test isolation stays "one database per test" via pytest-postgresql. API
  tests switch to `httpx2.AsyncClient` and `ASGITransport`. There is no
  committed `GET /debug/slow`. Before/after timings go in this log during
  implementation, measured against `HEAD /` while a temporary sleep route
  exists only in the working tree.
- `create_tables` and `delete_tables` are removed. Nothing calls them, and
  they take a synchronous engine.

## 2026-12-11 — ADR catalog removed

- **Decision:** The asyncpg driver, the disabled statement cache, the TLS
  mapping, and the pool of 5 + 5 stay in this log and in `design.md`.
  `docs/adr/` is not a project record. The owner decided this on 2026-12-11.
  Checked task 5.2 no longer requires an ADR file.

## Baseline

- 2026-12-10, still-sync app. Temporary `GET /debug/slow` ran
  `SELECT pg_sleep(2)` through the sync session inside an `async def` route.
  Five of those requests were started together, then `HEAD /` was timed.
  The route was deleted before the commit.
- Warm `HEAD /` with no sleep: 0.051 s.
- `HEAD /` during the five sleeps: 9.729 s.
- The five sleeps finished one after another at 2.014 s, 4.017 s, 6.022 s,
  8.026 s, and 10.028 s.
- 2026-12-10, async app, same procedure. `HEAD /` during the five sleeps:
  0.001 s. The five sleeps finished together at 2.021 s, 2.022 s, 2.022 s,
  2.022 s, and 2.022 s. The route was deleted before the commit.
