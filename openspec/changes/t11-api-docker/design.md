# Design

## Context

See `proposal.md` for why. Spec: `local-api-runtime`.

`infra/compose.yaml` runs `postgres:latest` and pgAdmin. The API is `uv run python -m app.main` on the host. `create_app(settings: Settings)` requires an argument, so `uvicorn app.main:create_app --factory` cannot call it. `backend/pyproject.toml` requires Python `>=3.14`. `alembic.ini` is resolved as `Path(__file__).parents[2] / "alembic.ini"`, which is `backend/alembic.ini` only while `main.py` lives at `backend/src/app/main.py`. A non-editable install moves `main.py` under `site-packages`. `APP_ENV=dev` still runs `alembic check` at startup and does not apply migrations. `GET /health` is 404.

## Goals / Non-Goals

**Goals:**

- One image, built with uv from `ghcr.io/astral-sh/uv`, whose runtime interpreter is CPython 3.14 from `python:3.14-slim-bookworm`.
- Dependency layers stay cached when only application source changes.
- Compose orders Postgres healthy, then `alembic upgrade head`, then the API.
- The image runs as a non-root user and has no env file in any layer.

**Non-Goals:**

- Publishing the image, a production Compose file, or a frontend service.
- Replacing the dev-only Alembic schema check. T1.5 still owns HTTP liveness.

## Decisions

### 1. Same CPython in the builder and the runtime

The builder stage is `python:3.14-slim-bookworm`. It copies the `uv` binary from `ghcr.io/astral-sh/uv`. Both stages use that Debian line so the venv's `/usr/local/bin/python` exists at runtime.

The T1.1 card names `python:3.13-slim`. That image cannot install this project. Alternative: `FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim`. Rejected as the default, because that image's interpreter path may differ from `python:3.14-slim` and the copied venv would then fail to start.

`uv sync` uses the system interpreter (`UV_PYTHON_PREFERENCE=only-system`), `--frozen`, and `--no-dev`.

### 2. Two syncs, explicit copies

Build context is the repository root. The Dockerfile is `infra/docker/api.Dockerfile`. Root `.dockerignore` drops `.git`, virtualenvs, tests, frontend, caches, and `.env*`.

First `uv sync --frozen --no-dev --no-install-project` sees only `backend/pyproject.toml` and `backend/uv.lock`, with a BuildKit cache mount on the uv cache. Then the image copies `backend/src`, `backend/alembic.ini`, and `backend/alembic`, and runs `uv sync --frozen --no-dev --no-editable`. A source-only rebuild reuses the first sync layer.

`--no-editable` keeps the runtime off a path that points back at the builder. The image still copies `src` and `alembic` because the migrate job and the dev schema check read those files from `/app`.

### 3. Alembic file lookup walks parents

Replace the fixed `parents[2]` lookup with a walk from `main.py` upward to the first `alembic.ini`. From the source tree that file is `backend/alembic.ini`. From a wheel installed at `/app/.venv/.../site-packages/app/main.py` the walk reaches `/app/alembic.ini`. Laptop `make local` and the dev lifespan check keep their current behavior.

### 4. Factory call loads settings at process start

`create_app(settings: Settings | None = None)` calls `load_settings()` only when `settings` is omitted. The image `CMD` is:

```text
uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers
```

`PATH` puts `/app/.venv/bin` first. Importing `app.main` still does not build an app. Tests that pass a `Settings` instance still get that instance.

### 5. Compose wiring

`api` and `migrate` share the image. `migrate` overrides the command to `alembic upgrade head`, sets `restart: "no"`, and disables the image health check. `api` depends on `migrate` with `service_completed_successfully`. `migrate` depends on `postgres` with `service_healthy`.

Both services use `env_file: ../backend/.env` and override `POSTGRES_HOST=postgres` and `POSTGRES_PORT=5432`. Compose `environment` wins over `env_file`, so the laptop values `localhost` and `5433` stay on the host and do not enter the containers. No env file is copied into the image.

pgAdmin and the existing Postgres volume stay. There is no frontend service.

The runtime user is a dedicated uid (10001), not root. `HEALTHCHECK` runs as that user and opens a TCP connection to `127.0.0.1:8000`. It does not request `GET /health`.

Image size is `docker image inspect --format '{{.Size}}'`. The root README records that byte size and the Compose command.

## Risks / Trade-offs

- [uv image Python path differs from official CPython] → Builder uses `python:3.14-slim-bookworm` and only copies the uv binary.
- [`.env` on the host uses `localhost:5433`] → Compose overrides host and port for `api` and `migrate` only.
- [Non-editable install hides `alembic.ini` from `parents[2]`] → Parent walk. A missing file fails the dev check and the migrate job instead of checking a wrong path.
- [Dev startup still runs `alembic check`] → Migrate finishes first, and the image contains `alembic/`. Staging and prod still skip the check. This change does not apply migrations from the API process.
- [Image over 300 MiB] → No dev dependencies, no uv cache in the image, no tests. The measured runtime image is 275599552 bytes. The owner raised the ceiling from 250 MiB to 300 MiB (314572800 bytes) on 2026-12-02. Do not delete runtime packages to chase the old card limit.
- [pgAdmin health check still uses the user `postgres`] → Left as it is. Defaults in the current Compose file match that user.

## Migration Plan

Local only. The Postgres volume name stays `notes_app_pgdata`. Adding services does not recreate it. Rollback is reverting the Dockerfile, Compose services, `.dockerignore`, the factory signature, and the Alembic path lookup. No revision is added or removed.

## Open Questions

None.
