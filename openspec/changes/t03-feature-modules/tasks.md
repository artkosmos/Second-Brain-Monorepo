# Tasks

## 1. Package layout

- [x] 1.1 Add hatchling, set `package = true`, and create `backend/src/app` so `uv sync --project backend` installs the package. Verify `uv run --project backend python -c "import app"` exits 0 and existing `uv run --project backend pytest -q` still passes.
- [x] 1.2 Point `ruff` `src`, `mypy` `files`, and `pytest` `pythonpath` at `src` and `tests`, including `alembic/env.py` for mypy. Verify `uv run --project backend ruff check backend` and `uv run --project backend mypy backend` still run the current tree.

## 2. Move code onto the package

- [x] 2.1 Move settings, database base/session, errors, and security helpers into `app.core`. Keep engine creation behavior unchanged. Update imports, including Alembic `env.py`. Verify `uv run --project backend pytest -q` and `uv run --project backend mypy backend` pass.
- [x] 2.2 Move auth, users, and notes into `app.modules`. Import every ORM model from `app.modules` so metadata stays complete. Delete the old top-level backend packages. Point the Makefile at `app.main`. Verify `uv run --project backend pytest -q` passes and a search under `backend/` finds no imports of the old top-level package names.
- [x] 2.3 Delete `GET /health`, `GET /info`, their schemas, and the README rows. Verify both paths return 404 and `uv run --project backend pytest -q` passes.

## 3. Services and transactions

- [x] 3.1 Add the notes repository `Protocol`, stop `commit()` inside the notes repository, and commit once in the notes service. The notes router calls the service and does not import ORM models or a session. Verify the existing notes API tests pass and a fake-repository unit test runs without the Postgres fixture.
- [x] 3.2 Add the users repository `Protocol` and a users service. The `/user/me` handler calls the service and does not import ORM models. Verify `test_me_returns_current_user` passes.
- [x] 3.3 Add auth repository protocols and an auth service. Registration and login commit once after both writes. The auth router does not receive a session and does not call `commit()`. Verify the auth API tests pass, including duplicate email and refresh-token reuse.

## 4. Factory and runtime settings

- [x] 4.1 Replace the import-time app and cached settings with `load_settings()` and `create_app(settings)`. Store settings, engine, and session factory on `app.state`, and read them from dependencies. Tests build their own app from explicit settings and do not monkeypatch `jwt_cookie_secure`. Update the Makefile entrypoint. Verify the existing API tests pass.
- [x] 4.2 Accept only `APP_ENV=dev|test|staging|prod`, and reject prod when `JWT_COOKIE_SECURE` is not true with an error that names `JWT_COOKIE_SECURE`. Document `APP_ENV` in `.env.example` and the backend README. Verify tests cover prod failure, prod success, dev with `false`, and `APP_ENV=development` failure.
- [x] 4.3 Run `alembic check` in the lifespan only when `APP_ENV=dev`. Test, staging, and prod startup skip it and do not apply migrations. Verify a test spies the check: called for `dev`, not called for `test`, `staging`, or `prod`.

## 5. Integration check

- [x] 5.1 Run the backend quality commands together: `uv run --project backend ruff check backend`, `uv run --project backend ruff format --check backend`, `uv run --project backend mypy backend`, and `uv run --project backend pytest -q`. Verify each exits 0.

## Workflow follow-up

- Human owner approves the plan, then implementation starts in a new chat.
- Archive this change only after the feature PR is merged and checks are green.
