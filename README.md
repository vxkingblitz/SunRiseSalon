# SunRiseSalon

CRM одного салона: вход сотрудников, закрытое создание мастеров/админов владельцем, список сотрудников и просмотр записей мастера с серверной изоляцией. identity и salon сохраняют независимые БД, технические API и отдельный Celery worker. Результаты: [bootstrap](docs/bootstrap-validation.md), [вход и экраны сотрудников](docs/employee-auth-validation.md).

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

Первого владельца создаёт интерактивная CLI после миграций. Публичной регистрации нет. Playwright не запускается.

## Локальный запуск

Из корня, после подготовки PATH из раздела выше:

```bash
test -f .env || cp .env.example .env
chmod 600 .env
# Отредактировать .env: заменить пароли и IDENTITY_SERVICE_TOKEN (32+ случайных символа).
# Для локального HTTP оставить AUTH_COOKIE_SECURE=false и разрешить http://127.0.0.1:5173.
# Не выполнять source .env.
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
(cd backend/services/identity && uv run python -m app.cli create-owner)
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

Откройте `http://127.0.0.1:5173/login`. CLI запрашивает логин, имя, пароль и повтор пароля; пароль скрыт, параметров пароля нет. Повторный `create-owner` сохраняет существующего владельца и пароль, без повторного запроса. CLI требует терминал, не передавайте пароль через pipe. После очистки `/tmp` восстановите инструменты: существующий `.venv` может ссылаться на удалённый runtime.

## Production Compose (локальная проверка)

После подготовки корневого .env, из корня:

```bash
docker compose -p sunrise-prod -f compose.prod.yaml config --quiet
docker compose -p sunrise-prod -f compose.prod.yaml up -d --build --wait
docker compose -p sunrise-prod -f compose.prod.yaml exec identity python -m app.cli create-owner
./scripts/smoke-prod.sh --project sunrise-prod
docker compose -p sunrise-prod -f compose.prod.yaml stop
```

Страница: https://localhost:8443. HTTP на 127.0.0.1:8080 отвечает 308 на HTTPS. Отдельный TLS proxy публикует HTTP/HTTPS; frontend/Nginx доступен только внутри Compose. Prometheus и Grafana публикуются только на loopback (9090/3000). Для других портов задайте `PRODUCTION_HTTP_PORT`, `PRODUCTION_HTTPS_PORT`, `PROMETHEUS_PORT`, `GRAFANA_PORT` в .env или перед Compose-командой; внутренние адреса — postgres:5432, redis:6379, API:8000. Dev и production могут работать одновременно с разными project names и volumes. Python/Node на production-хосте не нужны: frontend — статические файлы Nginx, не Vite. Smoke использует только Bash/Docker CLI и runtime внутри выбранных контейнеров.

Сначала healthy PostgreSQL, затем независимые identity-migrate/salon-migrate, затем соответствующие API; worker ждёт salon-migrate и Redis. Jobs вызывают `alembic upgrade head` напрямую и завершаются. API сами миграции не запускают. Не запускайте параллельные deployment/migration jobs. При ошибке смотрите `docker compose -p sunrise-prod -f compose.prod.yaml ps -a`: ошибка identity не блокирует независимый запуск salon/worker. Для явной повторной миграции остановите зависимые процессы и выполните `docker compose -p sunrise-prod -f compose.prod.yaml run --rm identity-migrate` (либо salon-migrate) единственным оператором.

## Конфигурация и версии

Прямые версии закреплены в двух pyproject.toml/uv.lock и frontend/package.json/package-lock.json; полный проверенный список и image digests — [отчёт](docs/bootstrap-validation.md). Python 3.13.16, Node 24.21.0, npm 11.19.0, uv 0.12.24; PostgreSQL 17.11, Redis 8.2.9, Nginx 1.30.5. Проверено на Linux x86_64, Bash 5.3.9, Docker 29.6.2, Compose 5.3.1.

Сырые IDENTITY_DB_PASSWORD/SALON_DB_PASSWORD задаются один раз в корневом .env. Используйте одинарные кавычки для @ / % # $: `IDENTITY_DB_PASSWORD='example@/%#$'`. Не делайте `source .env`; settings и Compose читают файл сами. Терминальные API читают только свой пароль. SQLAlchemy строит DSN без ручного encoding. Compose передаёт API только его DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD; административные и чужие credentials туда не попадают.

Для host API defaults: DB_HOST=127.0.0.1, DB_PORT=5432, DB_NAME=identity|salon, DB_USER=identity_app|salon_app. Process env имеет приоритет над файлом; например, из каталога identity: `DB_PASSWORD='override@/%#$' uv run uvicorn app.main:app --host 127.0.0.1 --port 8001`. Явный process env DATABASE_URL со схемой postgresql+psycopg полностью заменяет файловую конфигурацию. Его нельзя смешивать с явными DB_* process env полями. Не храните дублирующие DSN в .env. Worker читает только CELERY_BROKER_URL; result backend, business tasks и Beat отсутствуют. Smoke-local принимает собственные IDENTITY_DB_PASSWORD/SALON_DB_PASSWORD из process env перед значениями .env.

`IDENTITY_SERVICE_TOKEN` — один отдельный случайный секрет не короче 32 символов для identity и salon; генерируйте, например, `openssl rand -hex 32` и сохраните в защищённом .env. Он не передаётся frontend, worker и migration jobs. Host salon обращается к `IDENTITY_URL=http://127.0.0.1:8001`, контейнер salon — к `http://identity:8000`. `AUTH_ALLOWED_ORIGINS` — список доверенных браузерных Origin через запятую, без завершающего `/`; в production задайте только фактический HTTPS Origin, например `https://localhost:8443`. При смене HTTPS-порта обновите этот параметр. Production Compose принудительно задаёт `AUTH_COOKIE_SECURE=true`; host dev использует явное `false` из .env. Cookie HttpOnly/SameSite=Strict, сессия 12 часов; браузер не хранит пароль/сессионный токен в localStorage. Внутренний introspection закрыт внешним Nginx.

## Экраны и доступ

### Демо-данные для локального запуска

После запуска PostgreSQL и применения миграций обоих сервисов, из корня:

```bash
uv run --project backend/services/salon python scripts/seed_demo.py --project sunrise-dev --dry-run
uv run --project backend/services/salon python scripts/seed_demo.py --project sunrise-dev
```

Скрипт читает собственные IDENTITY_DB_PASSWORD/SALON_DB_PASSWORD из process env или корневого .env, использует loopback PostgreSQL (DB_PORT, по умолчанию 5432) и сверяет Docker project/health/volume/порт перед соединением. При настроенных BOOTSTRAP_TEST_ENV/TEST_* использует существующий guard тестового окружения. Docker CLI и доступ к daemon обязательны.

Добавляются `demo.admin`, `demo.master1`, `demo.master2`, `demo.master3` и до 45 записей: по три на мастера в день на пять дней с сегодняшней даты UTC+3. Общий пароль новых демо-сотрудников запрашивается дважды скрыто в терминале (12–128 символов); в аргументы, код и вывод он не попадает. Первый владелец создаётся отдельно через create-owner. `--date 2026-10-22 --days 7` задаёт другой период, `--days` допускает 1–31.

Повторный запуск для того же периода не дублирует записи и не меняет пароли существующих демо-сотрудников; занятые интервалы пропускаются. Если демо-логин уже занят другой учётной записью, заполнение отклоняется. `--dry-run` только читает БД и не запрашивает пароль. Базы фиксируются отдельно: при ошибке второй фазы уже добавленные сотрудники сохраняются, повторный запуск дозаполнит записи. Скрипт не создаёт схему и не удаляет данные.

`/` — состояние сервисов, `/login` — вход, `/users` — пагинируемый список всех сотрудников для админа/владельца, `/users/new` — закрытая регистрация только владельцем. Создавать второго владельца, назначать роли и удалять сотрудников через API этого этапа нельзя. Админ читает список, но не создаёт учётные записи и не сбрасывает пароли.

`/appointments` — записи на дату в UTC+3, `/appointments/:id` — карточка. Мастер получает только свои записи, включая прямые обращения к API; чужая карточка возвращает 404. Админ/владелец видят все записи. На новой БД список пуст: API/UI создания записей и тестового наполнения production нет. Снимки имени клиента/услуги хранятся в salon; статусы, отмена, перенос и история завершённых визитов будут спроектированы отдельно. Все строки сейчас занимают сохранённый интервал [начало, конец); смежные разрешены, пересечения одного мастера запрещены БД, включая конкурирующие транзакции.

`/password` меняет собственный пароль с подтверждением текущего и завершает все сессии. В списке сотрудников владелец может сбросить пароль мастера/админа; их сессии также отзываются. Восстановление владельца сохраняет его логин/id и отзывает все его сессии:

```bash
# Из backend/services/identity, после применения миграций
uv run python -m app.cli recover-owner
# Либо из корня для запущенного production Compose
docker compose -p sunrise-prod -f compose.prod.yaml exec identity python -m app.cli recover-owner
```

Миграции этого этапа: `identity_0002`, `salon_0002`, после независимых `*_0001`. Сначала backup и по одному оператору `alembic upgrade head` для каждого сервиса, затем CLI владельца и приложения. На новом volume migration jobs применяют схемы до запуска API; владельца создаёт оператор отдельно. Откат с удалением таблиц не выполняется автоматически; он требует отдельного разрешения и резервной копии.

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
UV_NO_SYNC=1 uv run --project backend/services/salon python -c 'import os, sys; sys.path.insert(0, "scripts"); from test_target import validate_target; validate_target(os.environ)'
(cd backend/services/identity && UV_NO_SYNC=1 uv run alembic upgrade head)
(cd backend/services/salon && UV_NO_SYNC=1 uv run alembic upgrade head)
UV_NO_SYNC=1 uv run --project backend/services/salon pytest backend/tests
docker compose -p "$TEST_COMPOSE_PROJECT" -f compose.dev.yaml stop
unset BOOTSTRAP_TEST_ENV TEST_COMPOSE_PROJECT TEST_IDENTITY_DATABASE_URL TEST_SALON_DATABASE_URL
```

Guard до соединения сверяет opt-in, префикс project, оба URL, Docker labels, health, volume и loopback-порт. Затем тесты проверяют current_database/current_user, изоляцию, привилегии, повторные миграции и конкурирующие интервалы записей. Production с неопубликованным PostgreSQL проверяйте smoke-prod, а не этим host-runner. Изменения данных и искусственные отказы разрешены только в подтверждённых sunrise-test-* окружениях с восстановлением процессов в finally.

HTTPS acceptance в `backend/tests/test_employee_runtime.py` дополнительно требует TEST_HTTPS_BASE_URL (без завершающего `/`), TEST_TLS_CA (путь к публичному сертификату тестового proxy), TEST_OWNER_LOGIN и TEST_OWNER_PASSWORD. Передавайте пароль через скрытый интерактивный `read -rs`, затем `export TEST_OWNER_PASSWORD`; после тестов удалите его из окружения `unset TEST_OWNER_PASSWORD`. Эти тесты создают синтетических сотрудников/записи и временно останавливают identity с восстановлением в finally. Выполняйте только на новом проверенном sunrise-test-* с опубликованным loopback PostgreSQL и настроенным HTTPS Origin; без TEST_HTTPS_BASE_URL они явно пропускаются, обычные unit-тесты их не обнаруживают. Команда после настройки TEST_*: `UV_NO_SYNC=1 uv run --project backend/services/salon pytest backend/tests`. Никакие volumes или тестовые данные автоматически не удаляются.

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
PRODUCTION_HTTP_PORT=8082 PRODUCTION_HTTPS_PORT=8445 PROMETHEUS_PORT=9092 GRAFANA_PORT=3002 docker compose -p "$restore_project" -f compose.prod.yaml up -d --build --wait
./scripts/smoke-prod.sh --project "$restore_project"
PRODUCTION_HTTP_PORT=8082 PRODUCTION_HTTPS_PORT=8445 PROMETHEUS_PORT=9092 GRAFANA_PORT=3002 docker compose -p "$restore_project" -f compose.prod.yaml stop
```

`--single-transaction` откатывает неудачное восстановление целиком. Роли создаются init-процедурой, не `pg_dump`; `--no-owner --no-acl` восстанавливает объекты под своей сервисной ролью, ограничения подключения остаются у нового кластера. Проверьте контрольные данные приложения и heads (`identity_0002`, `salon_0002`), затем повторите smoke исходного project. Dumps содержат данные и требуют защищённого внешнего хранения; `backups/` исключён из Git и Docker context. Для смены паролей существующих ролей нужна отдельная административная процедура, изменение init env их не меняет.

## HTTP-метрики API

Каждый API предоставляет внутренний GET `/metrics` в формате Prometheus text.
`http_requests_total{method,route,status}` считает завершённые запросы;
`http_request_duration_seconds{method,route}` — histogram длительности ответа
с buckets 0.005/0.01/0.025/0.05/0.1/0.25/0.5/1/2.5/5/10 секунд.
`route` — шаблон FastAPI (например `/items/{item_id}`), для неизвестных путей
`unmatched`; нестандартные методы обозначаются `OTHER`. Query, body, заголовки
и идентификаторы клиентов в метрики не попадают. Health и сам scrape исключены.
Пример после запроса неизвестного пути:
`http_requests_total{method="GET",route="unmatched",status="404"} 1.0`.
Counters сбрасываются при restart API; дашборд использует rate.
`up=1` означает успешный scrape, а готовность БД проверяется через `/health/ready`.
В dev `/metrics` доступен на loopback-портах 8001/8002; в production — внутри сети.

## HTTPS и мониторинг полного Compose

Перед запуском добавьте в существующий `.env` ключи из `.env.example`, включая
обязательный `GRAFANA_ADMIN_PASSWORD`. Не выполняйте source .env. Новые зависимости:
prometheus-client 0.22.1 в обоих API, Prometheus 3.5.0, Grafana 12.1.1,
OpenSSL 3.5.9-r0 в proxy; текущие версии платформ сохранены.

При первом старте proxy создаёт сертификат localhost на 365 дней (RSA 3072,
SHA-256; SAN localhost, 127.0.0.1, ::1). Ключ с правами 600 хранится в
`proxy_certs` выбранного project. Браузер покажет предупреждение о недоверенном
сертификате: доверяйте только сертификату своего локального стека. Для получения
публичного сертификата (из корня):

```bash
docker compose -p sunrise-prod -f compose.prod.yaml exec -T proxy cat /etc/nginx/certs/localhost.crt > /tmp/sunrise-localhost.crt
curl --cacert /tmp/sunrise-localhost.crt https://localhost:8443/api/identity/health/ready
```

Smoke сам получает публичный сертификат выбранного project и проверяет TLS с
hostname verification. Неполная, повреждённая, несовпадающая, просроченная пара
останавливает proxy без замены файлов. Для ручной ротации остановите только proxy,
сохраните обе старые части пары в защищённой копии, подготовьте новую полную пару
с теми же SAN/назначением serverAuth и загрузите её в существующий cert volume
одноразовым `docker compose run --no-deps --entrypoint sh proxy`; ключу задайте 600.
Проверьте соответствие ключа/сертификата и срок, запустите proxy и повторите smoke.
Не удаляйте volume и не копируйте закрытый ключ в Git/образ/логи.

Prometheus: http://127.0.0.1:9090; Grafana: http://127.0.0.1:3000 (admin и пароль
из окружения). Регистрация и анонимный доступ отключены. Источник Prometheus,
дашборд SunRiseSalon APIs и правила scrape-недоступности двух API создаются
автоматически. API опрашиваются каждые 15 секунд с timeout 5 секунд; история
Prometheus хранится 15 дней. Пустой трафик даёт нулевую частоту/долю ошибок,
p95 до появления запросов показывает No data. Экспортёров, cAdvisor и внешних
каналов оповещений нет. Правила вычисляются каждые 20 секунд, порог отказа — 30 секунд. Состояния alert отражают scrape, не готовность БД.

`prometheus_data`, `grafana_data`, `proxy_certs` имеют имена/labels выбранного
Compose project. Restart/recreate с теми же volumes сохраняет историю, настройки
и сертификат. pg_dump обеих БД **не** сохраняет мониторинг и TLS: эти volumes
копируются отдельно средствами резервного копирования Docker volumes после
остановки соответствующих сервисов; ключ требует защищённого хранения.
Изменение GRAFANA_ADMIN_PASSWORD не меняет пароль в уже существующей Grafana БД.
Для смены используйте UI Grafana: Administration → Users and access → Users →
admin → Change password; затем согласованно обновите .env (smoke использует его
актуальное значение). Не передавайте новый пароль аргументом CLI.

Dev-процессы/порты и compose.dev.yaml сохраняются; мониторинг и TLS относятся
к полному production Compose. Для параллельного тестового стека переопределяйте
все четыре порта. Остановка — compose stop, без удаления volumes.

## Учебные стенды ЛР 2 и ЛР 3

Учебное наложение использует API и фронтенд SunRiseSalon, отдельные сети и
тома проекта `sunrise-test-*`. Используйте свободные порты loopback. Для повторного запуска укажите исходный LAB_ENV_FILE. Для нового окружения выберите новое имя проекта и порты.

Запуск из корня

```bash
trial="$(mktemp -d)/delivery"
infra/labs/create-env.sh "$trial" sunrise-test-delivery 18880 18443
export LAB_ENV_FILE="$trial/.env"
infra/labs/compose.sh up -d --wait --scale salon=3 proxy
curl --cacert "$trial/certs/localhost.crt" -si https://localhost:18443/api/salon/health/ready
infra/labs/route.sh salon round-robin bootstrap
```

В учебной identity-БД выполняется цепочка сотрудников из-за двух существующих
файлов с ревизией `identity_0002`. TLS-сертификат для стенда создаётся на хосте.
Штатный Dockerfile прокси использует согласованную версию OpenSSL из
репозитория Alpine.

Сборка, проверка и наблюдение за выкладкой версии с совместимой схемой salon:

```bash
docker build --target test backend/services/salon
docker build --build-arg APP_VERSION=lab-b -t sunrise-lab-salon:lab-b backend/services/salon
infra/labs/observe-release.sh sunrise-lab-salon:lab-b "$trial/upgrade"
```

По окончании образ активного пула виден в `release.log`, HTTP-коды и версии —
в `summary.txt`. Для отката передайте образ предыдущей версии той же команде.
Активный маршрут хранится во frontend-контейнере. При его пересоздании учебный
маршрут инициализируется как `salon` и требует повторного выбора нужного пула.
GitHub Actions строит и проверяет образ, доставляет его по digest на временный
стенд и прикладывает журнал. Публикация и pull используют зашифрованные
GitHub Actions secrets `GHCR_WRITE_TOKEN` и `GHCR_READ_TOKEN` при их наличии.
Учебная ветка также вызывает workflow отката. Ручной workflow принимает два
тега и запускает их в одном новом стенде.

Для ЛР 3 задайте отдельный проект и порты:

```bash
trial="$(mktemp -d)/defense"
infra/labs/create-env.sh "$trial" sunrise-test-defense 18881 18444
export LAB_ENV_FILE="$trial/.env"
export LAB_DEFENSE=1 LAB_RATE_CONFIG=/etc/nginx/lab-limits/limits.conf
infra/labs/compose.sh up -d --wait --scale salon=3 proxy waf fail2ban
curl --cacert "$trial/certs/localhost.crt" -si https://localhost:18444/
curl --cacert "$trial/certs/localhost.crt" -si -H 'X-Lab-Check: sunrise-control' https://localhost:18444/
```

Для сравнения режимов выполните
`LAB_WAF_MODE=DetectionOnly infra/labs/compose.sh up -d --no-deps waf`, затем
пересоздайте WAF с обычным режимом через `infra/labs/compose.sh up -d --no-deps waf`.
Jail пишет правила в отдельный том. Внешний Nginx проверяет конфигурацию
и перечитывает правила при добавлении, удалении или истечении бана.
Завершайте стенд через `infra/labs/compose.sh stop`; тома сохраняются.
