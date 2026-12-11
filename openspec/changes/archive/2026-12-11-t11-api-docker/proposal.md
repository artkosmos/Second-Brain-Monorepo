# Proposal

## Why

The API runs only from a laptop virtualenv. There is no image and no single command that starts Postgres, applies migrations, and serves the API. Local setup depends on a hand-run `uv` process, and the current `infra/compose.yaml` starts only Postgres and pgAdmin.

## What Changes

- Add a multi-stage API image at `infra/docker/api.Dockerfile`. The builder uses `ghcr.io/astral-sh/uv` and `uv sync --frozen --no-dev`. The runtime is `python:3.14-slim`, non-root, with a `HEALTHCHECK`, and with no `.env` file in any layer.
- Run the API as `uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers`.
- Add a root `.dockerignore` that keeps tests, `.env*`, and caches out of the build context.
- Extend `infra/compose.yaml` with `api` (built from that Dockerfile) and a one-shot `migrate` service (`alembic upgrade head`). `api` starts only after `migrate` completes successfully. Postgres stays. pgAdmin stays.
- Record the built image size in the root README. The size must be under 300 MiB (314572800 bytes).
- Make `create_app` callable with no arguments so the uvicorn factory loads process settings at process start. Callers that pass a `Settings` instance keep that instance. Importing `app.main` still does not build an application.

## Capabilities

### New Capabilities

- `local-api-runtime`: A non-root API image and a local Compose stack that migrates, then serves the API, without putting secrets or the frontend into the image or the stack.

### Modified Capabilities

- None. `application-factory` still builds each app from settings and still does not build an app at import. `runtime-configuration` still limits `APP_ENV` and still runs the Alembic schema check only for `dev`. `GET /health` stays absent.

## Impact

- New `infra/docker/api.Dockerfile` and root `.dockerignore`.
- `infra/compose.yaml` gains `api` and `migrate`. Existing `postgres` and `pgadmin` services stay.
- `backend/src/app/main.py`: `create_app` accepts a missing settings argument and then calls `load_settings()`.
- Root `README.md`: one Compose command for the local stack, and the measured image size.
- No HTTP path, status code, or response-body change. No Alembic revision. No frontend file change.

## Scope

- Parent task: T1.1. Prerequisite change: archived `t03-feature-modules`.
- Execution mode: `standard`. The change is one infra slice. It does not change auth, the public HTTP contract, or the migration history. Release migration stays T1.2. Image constraints (non-root, no secrets, size, layer cache) are acceptance criteria of this change, not a separate security program.
- The owner approved this plan and `standard` mode on 2026-12-02. Implementation starts in a new chat.

## Non-goals

- A `frontend` Compose service. The owner excluded it from this change. The Next.js app keeps its current host dev command.
- HTTP liveness or readiness. `GET /health` stays removed. T1.5 owns that route. This change's `HEALTHCHECK` only checks that the process accepts TCP on port 8000.
- Release-pipeline migrations (T1.2), a registry publish, or a production Compose file.
- Removing pgAdmin from the local stack.
- Changing `APP_ENV` rules or running migrations inside API startup.

## Risks

- `backend/pyproject.toml` requires Python `>=3.14`. The T1.1 card names `python:3.13-slim`. An image on 3.13 cannot install the project. This change uses 3.14.
- A virtualenv built on the uv image breaks in `python:3.14-slim` if its interpreter path does not exist there. The design pins matching Debian and CPython lines and requires a container start as proof.
- `backend/.env` points Postgres at `localhost:5433`. Inside Compose that host is wrong. `api` and `migrate` must override `POSTGRES_HOST` and `POSTGRES_PORT` at runtime without copying `.env` into the image.
- `APP_ENV=dev` still runs `alembic check` on API startup, which needs `alembic.ini` and `alembic/` in the image. A runtime layer that copies only `.venv` and `src` would fail that check and the migrate job.
