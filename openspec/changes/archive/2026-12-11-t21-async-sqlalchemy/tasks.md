# Tasks

## 1. Baseline

- [x] 1.1 On the still-sync app, measure `HEAD /` while five parallel `SELECT pg_sleep(2)` requests run. A sleep route may exist only in the working tree. Write the `HEAD /` time into `decision-log.md`, then remove the route before the commit. Covers scenario "Debug sleep route is absent". Verify `rg -n "debug/slow" backend/src` finds nothing and the log has the before time.

## 2. Async session and call sites

- [x] 2.1 Add `asyncpg` and `pytest-asyncio` in `backend` and lock them. In the same change, switch the engine, session, repositories, services, and routers together so the tree stays type-clean. Build `postgresql+asyncpg` with no `sslmode` query. Engine: pool size 5, max overflow 5, pre-ping, recycle 300 seconds, `echo=True`, statement cache 0, `statement_timeout` 5000 ms, and `ssl="require"` in connect_args only when `APP_ENV` is `prod` and `POSTGRES_SSLMODE` is `require` (asyncpg verifies; no manual SSL context). `get_session` yields one `AsyncSession` and shutdown disposes the engine. Delete `create_tables` and `delete_tables`. Repository methods await the session and do not commit. Writing services await one `session.begin()`. Routers and `UsersService` await those methods. Fakes record commit or rollback from `begin()`. Services stay free of HTTP. Add `tests/test_async_engine.py` for the pool, the cache, and TLS. Covers scenarios "Engine pool bounds", "Engine disables the statement cache", "Require TLS", "A notes request does not use a synchronous session", "Registration writes user and refresh token together", "Repository add does not commit", "A failed write rolls back", and "Unit test supplies a fake repository". Verify with `cd backend && uv run pytest -v && uv run ruff check . && uv run mypy`.

## 3. Alembic

- [x] 3.1 Run online Alembic on an async engine with `NullPool` and the same connect arguments as the app. Call `alembic check` from the dev lifespan via `asyncio.to_thread`. Covers scenario "Online upgrade avoids the application pool". Verify with `cd backend && uv run alembic check`.

## 4. Async API tests

- [x] 4.1 Set `asyncio_mode = auto`. Keep the sync psycopg schema loader. Open test sessions with asyncpg and `NullPool` on that same database. Replace `TestClient` with `httpx2.AsyncClient` and `ASGITransport`, and override `get_session` with an async generator. Covers scenario "The next test starts empty". Verify with `cd backend && uv run pytest -v && uv run ruff check . && uv run mypy`.

## 5. Concurrency proof and ADR

- [x] 5.1 Add a test where `SELECT pg_sleep(2)` and `SELECT 1` run on two sessions and `SELECT 1` returns in under 500 ms. Add a test where a statement longer than 5 seconds is cancelled. Assert `GET /debug/slow` is 404. Covers scenarios "Sleep does not stall a parallel query", "Overlong statement is cancelled", and "Debug sleep route is absent". Verify with `cd backend && uv run pytest tests/test_async_concurrency.py tests/api -v`.
- [x] 5.2 Repeat the `HEAD /` measurement from task 1.1 against the async app, with the sleep route only in the working tree, and write the after time into `decision-log.md`. Add `docs/adr/0001-async-sqlalchemy.md` for the driver, the cache disable, the TLS mapping, and the pool of 5 + 5. Remove the route before the commit. Covers scenario "Debug sleep route is absent". Verify the log has both times, the ADR file exists, and `rg -n "debug/slow" backend/src` finds nothing.

## Workflow follow-up

- After a clean final review, archive this change before any feature pull request.
