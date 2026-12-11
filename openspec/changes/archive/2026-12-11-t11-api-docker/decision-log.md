# Decision log

## Sources

- `roadmap/tasks/P1/T1.1-docker.md` as read when this change was scoped. The card asks for a multi-stage API image, a non-root runtime, a health check, `.dockerignore`, Compose services `postgres`, `api`, and `migrate`, an optional frontend, an image under 250 MB, and a cached dependency layer.
- Owner message for this change: initialize the spec for T1.1 without the frontend.
- `backend/pyproject.toml`: `requires-python = ">=3.14"`.
- `openspec/specs/application-factory/spec.md`: `GET /health` and `GET /info` stay absent. An app is built from settings and is not created at import.
- `openspec/specs/runtime-configuration/spec.md`: Alembic schema check runs only when `APP_ENV=dev`. Startup does not apply migrations.
- `infra/compose.yaml`: Postgres and pgAdmin only. Root README documents pgAdmin on port 5051 and host Postgres on port 5433.
- `backend/src/app/main.py`: `create_app` requires `Settings`. Alembic path is `parents[2]`.

## Decisions

- Change id is `t11-api-docker`. Execution mode is `standard`. The owner approved this plan and `standard` mode on 2026-12-02.
- No frontend service. pgAdmin stays.
- Runtime image is `python:3.14-slim-bookworm`, not the card's `python:3.13-slim`. Python 3.13 cannot install the current project.
- Builder stage uses the official 3.14 slim image and copies `uv` from `ghcr.io/astral-sh/uv`, so the virtualenv interpreter exists in the runtime stage.
- `HEALTHCHECK` is a TCP connect to port 8000. It does not call `GET /health`. T1.5 still owns HTTP liveness.
- The image includes `alembic.ini` and `alembic/` because the migrate job and the dev schema check need them. It does not include tests, a toolchain, or env files.
- `create_app()` with no arguments loads process settings at call time. A passed `Settings` instance wins. This keeps the existing factory spec and makes the card's uvicorn `--factory` command valid.
- Inside Compose, `POSTGRES_HOST=postgres` and `POSTGRES_PORT=5432` override the host env file. The env file is not copied into the image.
- On 2026-12-02 the owner raised the image ceiling from 250 MiB (262144000 bytes) to 300 MiB (314572800 bytes). `docker image inspect` reported 275599552 bytes for the runtime image, and 275673187 bytes after the runtime user account. That build has no tests, no dev dependencies, and no uv cache. The size is CPython 3.14 slim plus the locked runtime wheels. Runtime packages stay.
