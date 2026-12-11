# Second Brain

## Prerequisites

- Docker
- Node.js 22 and pnpm 12. If `pnpm` is not on `PATH`: `corepack enable && corepack prepare pnpm@12.4.1 --activate`
- Python 3. From `backend`, run `uv sync` once (the `uv` binary is required; the environment appears in `backend/.venv`).

## Database

From the repository root:

```bash
docker compose -f infra/local.compose.yaml up
```

Starts Postgres (`localhost:5433`), applies migrations, then the API (`localhost:8000`) and pgAdmin (`http://127.0.0.1:5051`).

## Environment variables

Local `backend/.env`:

```bash
POSTGRES_HOST=localhost
POSTGRES_PORT=5433
POSTGRES_DB=<database>
POSTGRES_USER=<user>
POSTGRES_PASSWORD=<password>

APP_NAME=Notes API
APP_ENV=dev

JWT_COOKIE_NAME=access_token
JWT_REFRESH_COOKIE_NAME=refresh_token
JWT_SECRET=<secret>
JWT_ALGORITHM=HS256
JWT_ACCESS_EXPIRATION_TIME=900
JWT_REFRESH_EXPIRATION_TIME=259200
JWT_COOKIE_SECURE=false
```

`APP_ENV` accepts only `dev`, `staging`, or `prod`. For `dev` and `staging`, leave `JWT_COOKIE_SECURE=false`. For `prod`, set `JWT_COOKIE_SECURE=true`.

Three environments:

- **local** — the app on the laptop and a local database. `APP_ENV=dev`, `backend/.env`, `docker compose -f infra/local.compose.yaml up`.
- **stage** — the app in a container on the laptop and a remote Supabase database. `APP_ENV=staging`, `backend/.env.supabase`, `docker compose -f infra/stage-compose.yaml up`.
- **prod** — the API is deployed on Render: https://second-brain-api-19lq.onrender.com. `APP_ENV=prod`, secrets in the service Environment.

`backend/.env.supabase.example` is the environment template for the remote Supabase database. The fields match the local `.env`, plus `POSTGRES_SSLMODE=require` and the project host:

```bash
POSTGRES_HOST=<supabase-host>
POSTGRES_PORT=5432
POSTGRES_DB=<database>
POSTGRES_USER=<user>
POSTGRES_PASSWORD=<password>
POSTGRES_SSLMODE=require

APP_NAME=Notes API
APP_ENV=staging

JWT_COOKIE_NAME=access_token
JWT_REFRESH_COOKIE_NAME=refresh_token
JWT_SECRET=<secret>
JWT_ALGORITHM=HS256
JWT_ACCESS_EXPIRATION_TIME=900
JWT_REFRESH_EXPIRATION_TIME=259200
JWT_COOKIE_SECURE=false
```

## API

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.main
```

API: http://127.0.0.1:8000/docs

The same commands are in `backend/Makefile`: `make migrate-local`, `make local`, `make migrate-supabase`, `make supabase`.

Supabase from the laptop, `APP_ENV=staging`:

```bash
cd backend
DB_TARGET=supabase uv run alembic upgrade head
DB_TARGET=supabase uv run python -m app.main
```

The same stack in containers, from the root:

```bash
docker compose -f infra/stage-compose.yaml up
```

## Frontend

```bash
cd frontend
pnpm install
pnpm dev
```

UI: http://127.0.0.1:3000. Requests go to http://localhost:8000.

Production is hosted on Vercel at [second-brain-app-release.vercel.app](https://second-brain-app-release.vercel.app).

## OpenSpec

```bash
openspec update
```

This command updates the OpenSpec skills. OpenSpec's own default skills are stored in `~/.agents/skills`.

### OpenSpec execution modes

Type `/openspec-sdd` to plan or implement an OpenSpec change. Each proposal records a `standard` or `hard` mode, its rationale, and the human approval of the plan. A parent epic and dependencies on other changes are optional.

| Mode | When | What happens |
|---|---|---|
| `standard` | Local, low-risk changes | Tasks in order, the checks each task names, one commit per `## N` section, one final review before the PR. No `.sdd/` state or gates. |
| `hard` | Security, migrations, public contracts, destructive or cross-cutting changes | One implementer and one task reviewer per task, local state in `.sdd/`, retries, one commit when the section's last review is clean, gates G1–G4. |

Both modes record the reviewed `HEAD`, then a rollup commit when patterns change, then an archive commit, before the feature PR opens. The `OpenSpec / Archived` CI job fails while the PR's change is still active. To edit an archived change again, including when a PR comes back for rework, run `python3 scripts/openspec_archive.py unarchive <change-id>` first. That reverts only the archive commit. Details: `docs/sdd/workflow.md`. Agent procedures: `.cursor/skills/openspec-superpowers-sdd/execution-contract.md`.

### Task progress tracking

Hard-mode state lives in `.sdd/<change>/workflow-state.yaml`. It records the stage, the active task, and the next step so work can resume. Tasks stay in `openspec/changes/<change>/tasks.md`. The per-task review ledger is `.sdd/<change>/superpowers/progress.md`.

| Field | Meaning |
|---|---|
| `change_id` | Name of the OpenSpec change this file belongs to. |
| `stage` | Phase: `discovery`, `planning`, `implementation_ready`, `implementation`, `verification`, `archived`, `pr_open`. |
| `status` | `active` — work can continue. `blocked` — stop until an explicit `unblock`. |
| `active_task` | Number of the `tasks.md` item currently in progress. `null` — none is in progress. |
| `next_action` | The exact next step for a new session. |
| `current_role` | Who is leading the session: coordinator, spec author, reviewer, or `human_owner`. |
| `gates.g1`–`g4` | `passed`, `pending`, or `failed`. G1 is a strict spec check, G2 is plan approval, G3 is every task closed with a clean review, G4 is the final review. G4 also stores the reviewed commit in `head_sha`. |
| `retry` | How many times the current task was sent back, and the `max_review_retries` ceiling. |
| `blockers` | History of stop reasons. The current stop is `status: blocked`, not the mere presence of entries in the list. |
| `pull_request` | URL and head SHA of the feature PR. `cleanup` asks GitHub whether that URL is merged. |
