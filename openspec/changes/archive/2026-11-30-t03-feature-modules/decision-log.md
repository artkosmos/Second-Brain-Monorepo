# Decision log

## Sources

- `docs/ROADMAP.md` §2 target tree and §4 task T0.3.
- `docs/tasks/P0/T0.3-feature-modules.md` as read when this change was scoped. The card requires src layout, `core/`, feature modules, a service-owned commit, `create_app(settings)`, `APP_ENV`, repository `Protocol`s, and either removing the lifespan Alembic check or keeping it for local only.
- Current code: `backend/main.py` builds a global app and runs `alembic check` on startup; `backend/config/__init__.py` caches `Settings()`; repositories and `backend/routers/security.py` call `commit()`.

## Decisions

- Change id is `t03-feature-modules`. Branch is `feat/T0.3-feature-modules`.
- Allowed `APP_ENV` values are `dev`, `test`, `staging`, and `prod`. The owner renamed the laptop value from `local` to `dev`. `development` is rejected.
- Alembic schema check stays for `APP_ENV=dev` only. Staging and prod startup do not check or apply migrations. Release migration stays T1.2. Confirmed by the owner.
- The service is the layer above the repository. It performs every write in the use case and calls `session.commit()` once. Repositories no longer commit. A separate unit-of-work class is not added, because the service is that boundary.
- `APP_ENV` replaces the free-form `ENVIRONMENT` field. `DB_TARGET` still selects `.env` or `.env.supabase`. Confirmed by the owner.
- `GET /health` and `GET /info` are deleted. The owner called health a rudiment. `/info` lives in the same router, has no callers, and only echoes settings. T1.5 adds real liveness and readiness.
- The feature stays named `notes`. Confirmed by the owner. P2 renames it to `pages`.
- Tag ORM models move with notes. User moves to `users`. Refresh token moves to `auth`.
- Auth, user, and notes HTTP paths and status codes stay. Python import paths change.
