# Proposal

## Why

Backend code is grouped by technical layer (`routers/`, `schemas/`, `repositories/`, `dependencies/`). A change to one feature jumps across the tree, and each repository calls `commit()`, so two writes cannot share one transaction. The FastAPI app and `Settings` are created at import time, so tests patch process-wide globals instead of building an app with their own configuration.

## What Changes

- Move the backend package to `backend/src/app/` and group `auth`, `users`, and `notes` as feature modules. Each module owns router, service, repository, models, schemas, and dependencies. Shared infrastructure lives in `core/`.
- Add a service layer. Routers call services. Services call repositories. `commit()` happens once per use case in the service, not in the repository and not in the router.
- Replace the import-time `app = FastAPI(...)` with `create_app(settings) -> FastAPI`. Uvicorn and tests both call it. Tests pass their own settings and do not monkeypatch a global `Settings`.
- Read runtime settings with `pydantic-settings` and `APP_ENV=dev|test|staging|prod`. A prod process with `JWT_COOKIE_SECURE` other than `true` fails at startup with an explicit error.
- Run `alembic check` only when `APP_ENV=dev`. Staging and prod startup do not check or apply migrations.
- Describe each repository as a `typing.Protocol`. A service depends on that protocol so a test can pass a fake.
- Delete the rudiment routes `GET /health` and `GET /info`. Nothing in the app calls them. A real liveness check arrives in T1.5.
- **BREAKING** for Python imports and local tooling: `main`, `config`, `db`, `routers`, and the other top-level backend packages move under `app`. **BREAKING** for HTTP: `GET /health` and `GET /info` are removed. Auth, user, and notes paths, status codes, and response bodies stay the same.

## Capabilities

### New Capabilities

- `application-factory`: The API process and the test suite construct a FastAPI application from explicit settings.
- `runtime-configuration`: Startup reads `APP_ENV` and refuses a prod process whose JWT cookie is not marked secure. Schema checks stay off the staging and prod startup path.
- `feature-use-cases`: A feature use case is invoked without an HTTP request, writes through a repository protocol, and commits at most once at the service boundary.

### Modified Capabilities

- None. `openspec/specs/` has no capabilities yet.

## Impact

- Backend package layout, `backend/pyproject.toml`, `backend/Makefile`, `backend/pytest.ini`, Alembic `env.py`, and `.github/workflows/quality-gates.yml` (`ruff` / `mypy` paths).
- Test fixtures in `backend/tests/` stop importing a global `app` and stop monkeypatching `jwt_cookie_secure` on the process settings object.
- Existing API tests stay green. No frontend change and no database-schema change. `GET /health` and `GET /info` are removed.
- `notes` keeps its name in this change. P2 renames it to `pages`.

## Scope

- Src layout, `core/`, the three current features, the service/transaction boundary, `create_app`, environment settings, dev-only Alembic check, and repository protocols.
- Preserve current HTTP behavior for auth, user, and notes.
- Remove `GET /health` and `GET /info`.

## Non-goals

- Renaming `notes` to `pages`, async SQLAlchemy, new endpoints, or a new migration.
- Moving migration execution into the release pipeline (T1.2). This change only removes that check from non-dev startup.
- Logging, RFC 9457 problem details (T0.5), and the generated TypeScript client (T0.6).
- Changing cookie flags for dev or test. Prod validation requires the secure flag; it does not redesign auth.

## Risks

- Import moves can leave a stale module on `sys.path` and hide a circular import until mypy and pytest both run against the installed package.
- Splitting the auth router's current `flush` + `commit` across service and repository can drop the single-transaction register/login behavior if the service commits too early.
- Startup validation that reads the environment at import time would recreate the global-settings problem this change removes.
