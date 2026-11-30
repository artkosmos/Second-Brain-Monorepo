# Design

## Context

See `proposal.md` for why. Specs: `application-factory`, `runtime-configuration`, `feature-use-cases`.

Today the backend is a flat tree under `backend/` with `package = false`. `backend/db/base.py` builds a SQLAlchemy engine at import from `get_settings()`, and `get_settings()` is `lru_cache`d. `backend/main.py` builds one global `FastAPI` and runs `alembic check` on every startup. Tests import that `app` and monkeypatch `jwt_cookie_secure` on the cached settings object. `backend/routers/security.py` commits the session itself. Note and refresh-token repositories commit inside each write method.

HTTP routes that stay: `/auth/*`, `/user/me`, `/notes/*`. `GET /health` and `GET /info` are deleted. `DB_TARGET=supabase` still selects `.env.supabase` instead of `.env`.

## Goals / Non-Goals

**Goals:**

- One package, `app`, installed from `backend/src/app`.
- Feature code for auth, users, and notes lives in that feature's directory.
- `create_app(settings)` is the only way to build the serving app. Settings on that app are the settings the dependencies read.
- Prod settings fail closed when the JWT cookie is not secure.
- One commit per writing use case, inside the service.

**Non-Goals:**

- A separate unit-of-work type. The service calls `commit()` once.
- Renaming `notes` to `pages`.
- Changing HTTP status codes, cookie names, or the Alembic revision history.
- Running migrations on startup. T1.2 owns the release step.

## Decisions

### 1. Src layout with an explicit package name

`pyproject.toml` sets `package = true` and uses hatchling. The wheel package is `src/app`, because the distribution name `second-brain-api` is not the import name.

`uv sync` installs the package editable. Tests and Alembic import `app...`. `pytest.ini` sets `pythonpath = src` so a run that has not installed the package still resolves `app`. `mypy` `files` and `ruff` `src` point at `src` and `tests`. The quality-gates commands stay `ruff check backend` and `mypy backend`; the config under `backend/` must include `src/`.

Alternative: keep `package = false` and only add `src` to `PYTHONPATH`. Rejected. A path entry still lets a leftover top-level module shadow `app`.

### 2. Directory map

```text
backend/src/app/
  main.py                 # create_app(settings) -> FastAPI
  core/
    settings.py
    db.py                 # Base, engine factory, session factory
    security.py           # password hash, JWT, cookie read/write
    errors.py             # domain errors and HTTP handlers
  modules/
    auth/                 # router, service, repository, models, schemas, dependencies
    users/
    notes/
```

ORM models move with their feature: user to `users`, refresh token to `auth`, note and tag to `notes`. `Base` stays in `core/db.py` and does not import those models. `app/modules/__init__.py` imports every model module so Alembic sees one metadata registry. Feature modules do not import each other's routers.

Domain drafts that are neither ORM nor HTTP bodies stay in the feature as `drafts.py`.

`routers/health.py` and the `HealthResponse` / `AppInfoResponse` schemas are deleted. No replacement router is added. T1.5 adds the real liveness and readiness checks.

### 3. Engine and settings are created by the factory

`create_app(settings)` builds the engine and session factory from `settings` and stores both, plus `settings`, on `app.state`. Request dependencies read `app.state`. They do not call a cached `get_settings()`.

`load_settings()` reads the environment when called and is not cached. The uvicorn entrypoint in `main.py` calls `load_settings()` and then `create_app`. Alembic `env.py` calls `load_settings()` for its own short-lived engine. That CLI process is not the serving app.

`DB_TARGET` still chooses the env file. `APP_ENV` does not replace it.

The free-form `environment` field and the `ENVIRONMENT` variable go away. `APP_ENV` is a `Literal["dev", "test", "staging", "prod"]`. `.env.example` documents `APP_ENV=dev`.

Alternative: keep `lru_cache` and override the cache in tests. Rejected. The spec forbids patching an import-time settings object.

### 4. Prod cookie check is a settings validator

A `pydantic` model validator rejects `app_env == "prod"` when `jwt_cookie_secure` is not `true`. The error text includes `JWT_COOKIE_SECURE`. `dev`, `test`, and `staging` accept `false`. No serving app is constructed when this validator fails.

### 5. Alembic check stays on dev lifespan only

`create_app` registers a lifespan that runs `alembic check` only when `settings.app_env == "dev"`. `test`, `staging`, and `prod` skip it. No environment applies migrations during startup.

### 6. Service owns the transaction

`commit()` leaves the repository. The service is the higher boundary that controls the write.

Call direction is router to service to repository.

Repositories `add` and `flush`. They do not `commit` or `rollback`. Routers do not receive a session.

The service method is the use case. It performs every write, then `commit()` once. On failure it `rollback()` and raises a domain error (`NotFoundError`, conflict, storage). Existing HTTP handlers in `core/errors.py` map those errors. The service does not accept `Request` and does not raise `HTTPException`.

A separate unit-of-work class is not added. It would be a second object that only calls the same `commit()`. The service already has that control.

Registration is the two-write case: insert the user, flush, insert the refresh token, then one commit. A failure before that commit leaves both uncommitted.

Auth's service may depend on the users repository protocol. Users does not depend on auth.

### 7. Repository protocols are structural

Each feature defines a `typing.Protocol` with the methods its service calls. The SQL repository is the production implementation. A test fake is a plain object with the same methods. No `ABC` base class.

A unit test of a service constructs the service with the fake and does not open a database connection. Existing API tests still hit Postgres through `create_app` and a session override.

## Risks / Trade-offs

- [Stale top-level module on `sys.path` hides the move] → Delete the old packages in the same change. Run `ruff`, `mypy`, and `pytest` from `backend/` after `uv sync`.
- [Auth register/login splits one transaction into two commits] → One service method owns both writes. API tests cover register, duplicate email, and refresh reuse.
- [Alembic metadata misses a model] → `app.modules` imports every model module, and `env.py` imports that package before `target_metadata`.
- [CI `mypy backend` skips `src` because of `files`] → Set `files` to `src`, `tests`, and `alembic/env.py`.
- [Local `.env` still has `ENVIRONMENT=development`] → Settings fail until `APP_ENV=dev` is set. Document it in `.env.example` and the backend README.

## Migration Plan

1. Add the build backend and `src/app` package. Move modules without behavior changes, then fix imports.
2. Introduce services and move `commit()` out of repositories and routers.
3. Switch entrypoint and tests to `create_app(settings)`.
4. Add `APP_ENV` validation and the dev-only lifespan check.
5. Update Makefile targets, `.env.example`, README, and confirm quality-gates paths.

Rollback is reverting the branch. There is no data migration and no HTTP contract change.

## Open Questions

None. The dev-only Alembic check is the chosen reading of T0.3 item 7. The owner renamed the laptop value from `local` to `dev`.
