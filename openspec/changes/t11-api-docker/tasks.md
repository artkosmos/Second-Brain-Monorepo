# Tasks

## 1. Process entry

- [x] 1.1 Allow `create_app` to be called with no arguments. When `settings` is omitted, load process settings inside the call. When a `Settings` instance is passed, use that instance and do not call `load_settings`. Importing `app.main` still does not build an app. Verify with a unit test for both call shapes and with `uv run --project backend pytest -q`.
- [ ] 1.2 Resolve `alembic.ini` by walking parents of `main.py` and taking the first file that exists. From the source tree that file is `backend/alembic.ini`. Verify with a unit test of the resolved path and with `uv run --project backend pytest -q backend/tests/test_lifespan.py`.

## 2. API image

- [ ] 2.1 Add root `.dockerignore` excluding `.git`, virtualenvs, `backend/tests`, `tests`, `frontend`, `__pycache__`, tool caches, and `.env*`. Add `infra/docker/api.Dockerfile`: builder `python:3.14-slim-bookworm` with `uv` copied from `ghcr.io/astral-sh/uv`; first `uv sync --frozen --no-dev --no-install-project` on the lockfile only, with a uv cache mount; then copy `backend/src`, `backend/alembic.ini`, and `backend/alembic`; then `uv sync --frozen --no-dev --no-editable`. Runtime is `python:3.14-slim-bookworm`, user uid 10001, `PATH` starts with `/app/.venv/bin`, `CMD` is `uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers`, and `HEALTHCHECK` opens TCP to `127.0.0.1:8000`. Verify the Dockerfile and `.dockerignore` exist and name those inputs.
- [ ] 2.2 Build with `docker build -f infra/docker/api.Dockerfile -t second-brain-api .`. Verify `docker run --rm --entrypoint id second-brain-api` is not uid 0, `docker run --rm --entrypoint find second-brain-api /app -name '.env*' -o -name '.env'` prints nothing, `docker inspect --format '{{json .Config.Healthcheck}}' second-brain-api` mentions port 8000 and does not mention `/health`, and `docker image inspect second-brain-api --format '{{.Size}}'` is less than 262144000. Change one file under `backend/src` and rebuild. Verify the first `uv sync` layer is `CACHED`. Record the inspect size in the root README.

## 3. Local stack

- [ ] 3.1 Add `migrate` and `api` to `infra/compose.yaml`. Both build the image from the repo root. `migrate` runs `alembic upgrade head`, does not restart, and disables the image health check. It waits until `postgres` is healthy. `api` waits until `migrate` completes successfully. Both use `env_file: ../backend/.env` and override `POSTGRES_HOST=postgres` and `POSTGRES_PORT=5432`. Publish API port 8000. Keep `postgres`, pgAdmin, and the existing volume. Do not add a frontend service. Verify `docker compose -f infra/compose.yaml config` lists `postgres`, `pgadmin`, `migrate`, and `api`, and does not list `frontend`.
- [ ] 3.2 Run `docker compose -f infra/compose.yaml up`. Verify the migrate container exits 0, the API container stays up, `docker exec` on the API container prints a non-zero uid, `GET /health` on port 8000 returns 404, and the API logs show it connected to host `postgres`. Update the root README so the documented local start command is `docker compose -f infra/compose.yaml up` and it names API port 8000. Verify the README command matches that Compose file.

## Workflow follow-up

- Owner approved the plan and `standard` mode on 2026-12-02. Implementation starts in a new chat.
- Archive this change only after the feature PR is merged and checks are green.
