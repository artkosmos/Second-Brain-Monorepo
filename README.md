# Second Brain

## Предусловия

- Docker
- Node.js 22 и pnpm 12. Если `pnpm` нет в `PATH`: `corepack enable && corepack prepare pnpm@12.4.1 --activate`
- Python 3. Из `backend` один раз `uv sync` (нужен бинарь `uv`; окружение появится в `backend/.venv`).

## База

Из корня репозитория:

```bash
docker compose -f infra/local.compose.yaml up
```

Поднимает Postgres (`localhost:5433`), накатывает миграции, затем API (`localhost:8000`) и pgAdmin (`http://127.0.0.1:5051`).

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

`APP_ENV` принимает только `dev`, `staging` или `prod`. Для `dev` и `staging` оставь `JWT_COOKIE_SECURE=false`. Для `prod` нужно `JWT_COOKIE_SECURE=true`.

Три окружения:

- **local** — приложение на ноутбуке и локальная база. `APP_ENV=dev`, `backend/.env`, `docker compose -f infra/local.compose.yaml up`.
- **stage** — приложение в контейнере на ноутбуке и удалённая база Supabase. `APP_ENV=staging`, `backend/.env.supabase`, `docker compose -f infra/stage-compose.yaml up`.
- **prod** — приложение задеплоено на Render: https://second-brain-api-19lq.onrender.com. `APP_ENV=prod`, секреты в Environment сервиса.

`backend/.env.supabase.example` — шаблон окружения для доступа к удалённой базе на Supabase. Поля те же, что у локального `.env`, плюс `POSTGRES_SSLMODE=require` и хост проекта:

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

Те же команды есть в `backend/Makefile`: `make migrate-local`, `make local`, `make migrate-supabase`, `make supabase`.

Supabase с ноутбука, `APP_ENV=staging`:

```bash
cd backend
DB_TARGET=supabase uv run alembic upgrade head
DB_TARGET=supabase uv run python -m app.main
```

Тот же стек в контейнерах, из корня:

```bash
docker compose -f infra/stage-compose.yaml up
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

### Режимы выполнения OpenSpec

В `openspec/config.yaml` каждый proposal объявляет режим `standard` или `hard`, обоснование и **явное одобрение плана человеком до реализации**. Опционально указывают родительский epic и зависимости от других изменений.

| Режим | Когда | Что делать |
|---|---|---|
| `standard` | Локальные, низкорисковые изменения | Цикл OpenSpec apply, проверки из задач, обычное ревью feature PR. Локальный `.sdd/`, G1–G4 и ceremony Superpowers не обязательны. Контракт: `.cursor/skills/openspec-superpowers-sdd/execution-contract.md` (раздел Standard mode). |
| `hard` | Безопасность, миграции, публичные контракты, разрушительные или сквозные изменения | Скил `openspec-superpowers-sdd`, `subagent-driven-development`, локальные evidence, `set-task` / `retry` / `complete-task` / `reset-rejected-task-commit`, ворота G1–G4. Подробно: `docs/sdd/workflow.md` и тот же `execution-contract.md` (Hard mode). |

**Коммиты на задачу.** Каждая закрытая задача `X.Y` — ровно один достижимый коммит с трейлером `OpenSpec-Task: <change-id>#X.Y` в теле сообщения. Feature PR помечают один раз: `OpenSpec-Change: <change-id>` (шаблон в `.github/pull_request_template.md`). В `.md` файлы `openspec:` маркеры не ставят.

**Сброс после проваленного ревью (hard).** После `retry` с провалом вызовите `python3 scripts/sdd_state.py reset-rejected-task-commit <change> --task <id>`. По умолчанию soft reset (`git reset --soft`); `--hard` — только если оставлять diff небезопасно. Следующий коммит задачи снова несёт один `OpenSpec-Task`.

**Непрерывная hard-сессия.** После чистого ревью, галочки, ledger и `complete-task` сразу `set-task` на следующую незавершённую задачу в той же сессии. Остановка — только при `all_done`, блокировке, неоднозначности или явном прерывании пользователя.

**Валидатор трейлеров.** `python3 scripts/validate_task_commits.py validate-active` — в CI (`.github/workflows/quality-gates.yml`) на каждом PR; перед прохождением G3 в hard-mode `sdd_state` проверяет трейлеры для изменения.

**Тесты SDD.** Полный `python3 -m unittest discover -s tests/sdd` запускается в том же CI и один раз в evidence G4, если change трогает SDD-скрипты или `tests/sdd`. Перед каждым коммитом задачи его не запускают, и pre-commit его не вызывает. На задаче запускают модуль тестов по изменённым файлам. Задачи продукта `tests/sdd` не гоняют.

**Pull request.** Feature PR не создаётся без явного «да» в текущем чате. После G4 агент останавливается и спрашивает. `archive` переносит change инструментами OpenSpec, делает локальный коммит и сразу удаляет `.sdd/<change>`. После этого предлагает MR: push и `gh pr create` только если человек согласен.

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
| `archive` | Поля на случай ручной отметки. Команда `archive` их не пишет: после коммита локальный state удаляется. |

Дополнительно список задач и галочки ведутся в `openspec/changes/<change>/tasks.md`. Закрытые после ревью пункты реализации — в `.sdd/<change>/superpowers/progress.md`.
