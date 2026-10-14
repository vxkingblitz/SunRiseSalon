# SunRiseSalon

CRM одного салона. Инфраструктурный каркас содержит два технических API, страницу состояния и отдельный Celery worker. Авторизация и функции CRM будут добавлены отдельными изменениями. Результаты проверок: [docs/bootstrap-validation.md](docs/bootstrap-validation.md).

## Подготовка инструментов (Linux x86_64)

Согласованы Python 3.13.16, Node 24.21.0 с npm 11.19.0, uv 0.12.24. Для воспроизведения текущей проверки без изменения системных установок:

```bash
mkdir -p /tmp/sunrise-toolchain
curl -fLsS https://github.com/astral-sh/uv/releases/download/0.12.24/uv-x86_64-unknown-linux-gnu.tar.gz -o /tmp/sunrise-uv.tar.gz
tar -xzf /tmp/sunrise-uv.tar.gz -C /tmp/sunrise-toolchain
curl -fLsS https://nodejs.org/dist/v24.21.0/node-v24.21.0-linux-x64.tar.xz -o /tmp/sunrise-node.tar.xz
tar -xJf /tmp/sunrise-node.tar.xz -C /tmp/sunrise-toolchain
export PATH="/tmp/sunrise-toolchain/node-v24.21.0-linux-x64/bin:/tmp/sunrise-toolchain/uv-x86_64-unknown-linux-gnu:$PATH"
export UV_PYTHON_INSTALL_DIR=/tmp/sunrise-toolchain/python
export UV_CACHE_DIR=/tmp/sunrise-uv-cache
uv python install 3.13.16 --no-bin
uv python find 3.13.16
uv --version
node --version
npm --version
bash --version
docker compose version
docker info
```

`/tmp` очищается системой: при необходимости повторить подготовку. Для Docker нужны работающий daemon и доступ пользователя к его socket. Production требует только Bash и Docker/Compose на хосте.

Авторизация и `create-owner` будут реализованы отдельным изменением. Playwright не запускается.

## Локальный запуск каркаса

Из корня, после подготовки PATH из раздела выше:

```bash
test -f .env || cp .env.example .env
chmod 600 .env
# Отредактировать .env: заменить пароли. Не выполнять source .env.
docker compose -p sunrise-dev -f compose.dev.yaml up -d --wait postgres redis
uv sync --locked --project backend/services/identity
uv sync --locked --project backend/services/salon
cd frontend
npm ci
```

Миграции — из корня перед API, явно и последовательно:

```bash
(cd backend/services/identity && uv run alembic upgrade head)
(cd backend/services/salon && uv run alembic upgrade head)
```

Каждый процесс — в отдельном терминале с подготовленным PATH:

```bash
# Каталог backend/services/identity
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
# Каталог backend/services/salon
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8002
# Каталог backend/services/salon (отдельный процесс)
uv run celery -A app.worker:celery_app worker --queues salon --hostname 'salon@%h' --concurrency 2 --loglevel INFO
# Каталог frontend
npm run dev
```

Из корня:

```bash
./scripts/check.sh
./scripts/smoke-local.sh --project sunrise-dev
docker compose -p sunrise-dev -f compose.dev.yaml stop
```

Host-порты: PostgreSQL 5432, Redis 6379, API 8001/8002, Vite 5173; все на 127.0.0.1. Для приёмки с изменением данных используйте отдельный `sunrise-test-*` project. Не запускайте два dev-project одновременно на одинаковых портах. Smoke проверяет уже работающий стек и не запускает миграции/процессы. Ctrl+C останавливает host-процессы; volumes сохраняются. Изменение паролей в .env не меняет уже созданные роли PostgreSQL.

## Production Compose (локальная проверка)

После подготовки корневого .env, из корня:

```bash
docker compose -p sunrise-prod -f compose.prod.yaml config --quiet
docker compose -p sunrise-prod -f compose.prod.yaml up -d --build --wait
./scripts/smoke-prod.sh --project sunrise-prod
docker compose -p sunrise-prod -f compose.prod.yaml stop
```

Страница: http://127.0.0.1:8080. Только Nginx публикует host-порт. Для другого порта задайте `PRODUCTION_HTTP_PORT` в .env или перед Compose-командой; внутренние адреса — postgres:5432, redis:6379, API:8000. Dev и production могут работать одновременно с разными project names и volumes. Python/Node на production-хосте не нужны: frontend — статические файлы Nginx, не Vite. Smoke использует только Bash/Docker CLI и runtime внутри выбранных контейнеров.

Сначала healthy PostgreSQL, затем независимые identity-migrate/salon-migrate, затем соответствующие API; worker ждёт salon-migrate и Redis. Jobs вызывают `alembic upgrade head` напрямую и завершаются. API сами миграции не запускают. Не запускайте параллельные deployment/migration jobs. При ошибке смотрите `docker compose -p sunrise-prod -f compose.prod.yaml ps -a`: ошибка identity не блокирует независимый запуск salon/worker. Для явной повторной миграции остановите зависимые процессы и выполните `docker compose -p sunrise-prod -f compose.prod.yaml run --rm identity-migrate` (либо salon-migrate) единственным оператором.

## Конфигурация и версии

Прямые версии закреплены в двух pyproject.toml/uv.lock и frontend/package.json/package-lock.json; полный проверенный список и image digests — [отчёт](docs/bootstrap-validation.md). Python 3.13.16, Node 24.21.0, npm 11.19.0, uv 0.12.24; PostgreSQL 17.11, Redis 8.2.9, Nginx 1.30.5. Проверено на Linux x86_64, Bash 5.3.9, Docker 29.6.2, Compose 5.3.1.

Сырые IDENTITY_DB_PASSWORD/SALON_DB_PASSWORD задаются один раз в корневом .env. Используйте одинарные кавычки для @ / % # $: `IDENTITY_DB_PASSWORD='example@/%#$'`. Не делайте `source .env`; settings и Compose читают файл сами. Терминальные API читают только свой пароль. SQLAlchemy строит DSN без ручного encoding. Compose передаёт API только его DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD; административные и чужие credentials туда не попадают.

Для host API defaults: DB_HOST=127.0.0.1, DB_PORT=5432, DB_NAME=identity|salon, DB_USER=identity_app|salon_app. Process env имеет приоритет над файлом; например, из каталога identity: `DB_PASSWORD='override@/%#$' uv run uvicorn app.main:app --host 127.0.0.1 --port 8001`. Явный process env DATABASE_URL со схемой postgresql+psycopg полностью заменяет файловую конфигурацию. Его нельзя смешивать с явными DB_* process env полями. Не храните дублирующие DSN в .env. Worker читает только CELERY_BROKER_URL; result backend, business tasks и Beat отсутствуют.

Live возвращает alive без инфраструктуры, ready выполняет SELECT 1 в своей БД с общим deadline 3 с и максимум двумя SQL probes на API-процесс. Redis не участвует в API readiness. Для гарантированного завершения зависшего libpq используются ограниченные дочерние процессы; их credentials передаются через stdin и не логируются. В образах зависимости заранее скомпилированы в bytecode.

## Проверки

`./scripts/check.sh` работает и при вызове по абсолютному пути из другого cwd. Он не устанавливает зависимости: сначала нужны `uv sync --locked` в каждом сервисе и `npm ci` во frontend. FAIL/NOT RUN дают ненулевой итог; независимые проверки продолжаются. Внутри — pytest, Ruff check/format и mypy каждого сервиса; ESLint, Vitest и build фронтенда. Все установки из locks повторяемы; stale manifests отклоняются. Playwright и browser mode не подключены и не запускаются.

Отдельные команды из каталога сервиса: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app`. Из frontend: `npm run lint`, `npm run test -- --run`, `npm run build`. Обычные тесты не требуют Docker. Инфраструктурные acceptance-сценарии описаны в [отчёте](docs/bootstrap-validation.md) и [production checklist](docs/production-acceptance.md).

Изменяющий данные host-runner запускается только на новом тестовом dev-project; сначала освободите 5432/6379 от других dev-стеков. Следующие команды выполняются из корня после locked-установки. DSN здесь явно строятся из собственной конфигурации сервисов, не выводятся в терминал; сам runner не читает обычный .env и не имеет fallback:

```bash
export BOOTSTRAP_TEST_ENV=1
export TEST_COMPOSE_PROJECT=sunrise-test-local
docker compose -p "$TEST_COMPOSE_PROJECT" -f compose.dev.yaml up -d --wait postgres redis
export TEST_IDENTITY_DATABASE_URL="$(cd backend/services/identity && UV_NO_SYNC=1 uv run python -c 'from app.settings import load_settings; print(load_settings().database_url.render_as_string(hide_password=False))')"
export TEST_SALON_DATABASE_URL="$(cd backend/services/salon && UV_NO_SYNC=1 uv run python -c 'from app.settings import load_settings; print(load_settings().database_url.render_as_string(hide_password=False))')"
UV_NO_SYNC=1 uv run --project backend/services/salon pytest backend/tests
docker compose -p "$TEST_COMPOSE_PROJECT" -f compose.dev.yaml stop
unset BOOTSTRAP_TEST_ENV TEST_COMPOSE_PROJECT TEST_IDENTITY_DATABASE_URL TEST_SALON_DATABASE_URL
```

Guard до соединения сверяет opt-in, префикс project, оба URL, Docker labels, health, volume и loopback-порт. Затем тесты проверяют current_database/current_user, изоляцию, привилегии и повторные миграции. Production с неопубликованным PostgreSQL проверяйте smoke-prod, а не этим host-runner. Изменения данных и искусственные отказы разрешены только в подтверждённых sunrise-test-* окружениях с восстановлением процессов в finally.

## Резервная копия и тестовое восстановление

Ниже источник только читается. Восстановление выполняется в **новом** project/volume, без `--clean`, удаления БД или volumes. Выполнять из корня в Bash, с действующим .env. Для приёмки `source_project=sunrise-test-bootstrap-prod`; для своего стека подставить его точное имя. Остановить независимые migration/deployment jobs на время процедуры.

```bash
set -euo pipefail
umask 077
source_project=sunrise-prod
restore_project="sunrise-test-restore-$(date -u +%Y%m%d%H%M%S)"
mkdir -p backups
backup_dir="backups/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir "$backup_dir"
for service in identity salon; do
  docker compose -p "$source_project" -f compose.prod.yaml exec -T postgres \
    sh -c 'pg_dump -U "$POSTGRES_USER" -d "$1" --format=custom' sh "$service" \
    > "$backup_dir/$service.dump"
done
# Новый PostgreSQL создаёт сервисные роли, БД и ограничения CONNECT через init.sql.
docker compose -p "$restore_project" -f compose.prod.yaml up -d --wait postgres
for service in identity salon; do
  docker compose -p "$restore_project" -f compose.prod.yaml exec -T postgres sh -c '
    case "$1" in
      identity) export PGPASSWORD="$IDENTITY_DB_PASSWORD" ;;
      salon) export PGPASSWORD="$SALON_DB_PASSWORD" ;;
      *) exit 2 ;;
    esac
    exec pg_restore --host=127.0.0.1 --username="${1}_app" --dbname="$1" \
      --no-owner --no-acl --single-transaction
  ' sh "$service" < "$backup_dir/$service.dump"
done
PRODUCTION_HTTP_PORT=8082 docker compose -p "$restore_project" -f compose.prod.yaml up -d --build --wait
./scripts/smoke-prod.sh --project "$restore_project"
PRODUCTION_HTTP_PORT=8082 docker compose -p "$restore_project" -f compose.prod.yaml stop
```

`--single-transaction` откатывает неудачное восстановление целиком. Роли создаются init-процедурой, не `pg_dump`; `--no-owner --no-acl` восстанавливает объекты под своей сервисной ролью, ограничения подключения остаются у нового кластера. Проверьте контрольные данные приложения и heads (`identity_0001`, `salon_0001`), затем повторите smoke исходного project. Dumps содержат данные и требуют защищённого внешнего хранения; `backups/` исключён из Git и Docker context. Для смены паролей существующих ролей нужна отдельная административная процедура, изменение init env их не меняет.
