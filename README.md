# Second Brain

## Предусловия

- Docker
- Node.js 22 и pnpm 12. Если `pnpm` нет в `PATH`: `corepack enable && corepack prepare pnpm@12.4.1 --activate`
- Python 3. Из `backend` один раз `uv sync` (нужен бинарь `uv`; окружение появится в `backend/.venv`).

## База

Из корня репозитория:

```bash
docker compose -f infra/compose.yaml up -d
```

Postgres слушает `localhost:5433`. База, пользователь и пароль — свои, те же, что в `backend/.env`.

pgAdmin: http://127.0.0.1:5051. Почту и пароль задай сам, в репозиторий их не клади.

## Переменные окружения

Локальный `backend/.env`:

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

`APP_ENV` принимает только `dev`, `test`, `staging` или `prod`. Для `prod` нужно `JWT_COOKIE_SECURE=true`.

Для локального HTTP оставь `JWT_COOKIE_SECURE=false`.

`backend/.env.supabase.example` — шаблон окружения для доступа к удалённой базе на Supabase. Поля те же, что у локального `.env`, плюс `POSTGRES_SSLMODE=require` и хост проекта:

```bash
POSTGRES_HOST=<supabase-host>
POSTGRES_PORT=5432
POSTGRES_DB=<database>
POSTGRES_USER=<user>
POSTGRES_PASSWORD=<password>
POSTGRES_SSLMODE=require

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

## API

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python main.py
```

API: http://127.0.0.1:8000/docs

Те же команды есть в `backend/Makefile`: `make migrate-local`, `make local`, `make migrate-supabase`, `make supabase`.

Supabase:

```bash
cd backend
DB_TARGET=supabase uv run alembic upgrade head
DB_TARGET=supabase uv run python main.py
```

## Фронт

```bash
cd frontend
pnpm install
pnpm dev
```

UI: http://127.0.0.1:3000. Запросы идут на http://localhost:8000.

## OpenSpec

Скилы OpenSpec в `.agents/skills/` ставит сам CLI. Файл `.agents/skills/.openspec-target` называет агента, для которого они установлены, и `openspec update` обновляет скилы по этой привязке.

После обновления пакета `@fission-ai/openspec` из корня репозитория:

```bash
openspec update
```

Команда перезаписывает привязанные скилы в `.agents/skills/` и машинную копию в `~/.agents/skills`. В git попадает diff только тех файлов, чей текст изменился.

Тот же номер версии стоит в CI: `quality-gates.yml` ставит `@fission-ai/openspec@2.2.0`. Версию в этом workflow и `openspec update` обновляют вместе.

`openspec update` не меняет `.cursor/skills/openspec-superpowers-sdd`. Этот скил — локальный мост к Superpowers. Его меняют отдельно, если новая версия CLI сменит команды вроде `openspec archive` или `openspec instructions apply`.

### Отслеживание процесса задачи

Состояние одной сессии реализации лежит в `.sdd/<change>/workflow-state.yaml`. Файл в формате JSON.

| Поле | Смысл |
|---|---|
| `change_id` | Имя изменения OpenSpec, к которому относится файл. |
| `stage` | Фаза: `discovery`, `planning`, `implementation_ready`, `implementation`, `verification`, `pr_open`, `awaiting_archive`, `archived`. |
| `status` | `active` — работу можно продолжать. `blocked` — стоп до явного `unblock`. |
| `active_task` | Номер пункта из `tasks.md`, который сейчас выполняется. `null` — ни один не в работе. |
| `next_action` | Точный следующий шаг для новой сессии. |
| `current_role` | Кто ведёт сессию: координатор, автор спеки, ревьюер или `human_owner`. |
| `gates.g1`–`g4` | Ворота. `passed` — пройдено, `pending` — ещё нет, `failed` — не пройдено. G1 — строгая проверка спеки, G2 — одобрение плана, G3 — все пункты закрыты, G4 — финальное ревью. |
| `retry` | Сколько раз текущую задачу вернули на доработку, и потолок `max_review_retries`. |
| `blockers` | История причин остановки. Текущий стоп — это `status: blocked`, не само наличие записей в списке. |
| `pull_request` | URL и head SHA feature PR. Команда `archive` спрашивает GitHub, влит ли этот URL. |
| `archive` | URL архивного PR, который создаёт команда `archive` после подтверждённого merge. |

Дополнительно список задач и галочки ведутся в `openspec/changes/<change>/tasks.md`. Закрытые после ревью пункты реализации — в `.sdd/<change>/superpowers/progress.md`.
