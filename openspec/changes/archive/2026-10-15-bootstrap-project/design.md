## Context

Мотивация и область — [proposal.md](proposal.md). На момент подготовки плана в checkout отсутствовали приложения, тесты, Docker-конфигурация и manifests; README содержит две строки, .gitignore ориентирован на Python. Доменных main specs нет. AGENTS.md содержит целевые команды и бизнес-правила, которые нужно сохранить. OpenSpec CLI доступен (1.12.0); изменение создано стандартной схемой `spec-driven`.

Исходные host-инструменты отличались от выбранных: Python 3.14.4 и Node 24.18.0; uv отсутствует в PATH. Их наличие не подтверждает работоспособность согласованных версий. На этапе планирования зависимости не устанавливаются и контейнеры не запускаются.

## Goals / Non-Goals

**Goals:** независимые пакеты сервисов, проверяемые технические контракты, изоляция БД, одинаковый код в терминальном и контейнерном запуске, воспроизводимая установка и доказательство запуска без браузерной автоматизации. Требования — пять файлов в `specs/` этого изменения.

**Non-Goals:** доменные модели/API, CLI владельца и авторизация, автоматическое управление сертификатами, инфраструктура нескольких хостов, дополнительный API gateway, business tasks и scheduler. Не создавать фиктивную авторизацию или временные доменные таблицы «для каркаса». Playwright не устанавливать/подключать в этом каркасе: его точная версия и отдельный e2e-сценарий будут согласованы перед явно запрошенной e2e-работой.

## Decisions

### 1. Пакеты и версии

Два независимых `backend/services/<service>/` с `app/main.py`, `app/settings.py`, `app/db.py`, `tests/`, `migrations/`, `alembic.ini`, `pyproject.toml`, `uv.lock`, `.python-version`, Dockerfile. В salon дополнительно `app/worker.py`, без `tasks.py`. Не вводить общий Python-пакет или объединённый uv workspace: небольшое повторение технического кода сохраняет независимость сборок и миграций.

| Платформа/инструмент | Согласованная версия | Фиксация |
| --- | --- | --- |
| Python | 3.13.16, стандартный CPython | .python-version каждого сервиса, requires-python `>=3.13,<3.14`, image |
| Node.js | 24.21.0 LTS | frontend/.nvmrc, engines, image |
| PostgreSQL | 17.11 | полный Debian image tag + digest |
| Redis | 8.2.9 | полный Alpine image tag + digest |
| Nginx | 1.30.5 | полный Alpine image tag + digest |
| uv | 0.12.24 | README, required-version, image для копирования executable |
| npm | 11.19.0, bundled в официальном Node 24.21.0 | packageManager, engines, README |

| Пакет | Версия | Где и зачем |
| --- | --- | --- |
| fastapi | 0.143.0 | оба API |
| uvicorn | 0.53.0 | оба API; bare-пакет, reload с штатным polling |
| sqlalchemy | 2.0.54 | оба сервиса, синхронный engine |
| alembic | 1.20.0 | оба сервиса, отдельные миграции |
| psycopg[binary] | 3.3.6 | оба сервиса, один драйвер для API и миграций |
| pydantic | 2.14.0 | оба сервиса, модели технических ответов/настроек |
| pydantic-settings | 2.15.0 | оба сервиса, окружение |
| celery[redis] | 5.6.3 | только salon, worker и Redis transport |
| pytest | 9.1.1 | dev обоих сервисов |
| ruff | 0.16.10 | dev обоих сервисов, lint/format |
| mypy | 2.4.0 | dev обоих сервисов, `mypy app` |
| httpx | 0.28.1 | dev обоих сервисов, TestClient; production smoke его не использует |
| vue | 3.5.43 | frontend runtime |
| vue-router | 4.6.4 | frontend runtime, явные маршруты |
| pinia | 3.0.4 | frontend runtime, состояние API |
| vite | 8.3.4 | frontend dev/build |
| @vitejs/plugin-vue | 6.0.9 | frontend dev, SFC |
| vitest | 5.0.3 | frontend dev |
| @vue/test-utils | 2.5.1 | frontend dev, компоненты |
| jsdom | 30.1.2 | frontend dev, DOM без браузерного движка |
| eslint | 10.12.0 | frontend dev, flat config |
| @eslint/js | 10.0.1 | frontend dev, базовые правила |
| eslint-plugin-vue | 10.11.1 | frontend dev, Vue recommended |
| vue-eslint-parser | 10.4.1 | frontend dev, .vue parser |
| globals | 17.12.0 | frontend dev, browser/node globals |

Это согласованные прямые зависимости, не новые предложения. Транзитивные Starlette, Pydantic Core, Redis client, Kombu и прочие фиксируются резолверами в lock-файлах; версии Redis server и Redis client независимы. `uv sync --locked` и `npm ci` не обновляют locks. Python приложения не публикуются как wheels: uv application project без отдельного build backend. pytest-asyncio, testcontainers, requests, Axios, дополнительные линтеры/форматтеры, CLI framework и task runner не нужны. Для frontend использовать штатный fetch.

Альтернативы: async SQLAlchemy увеличивает сложность миграций и worker, не давая каркасу нужного поведения; FastAPI standard extra добавляет ненужные CLI/дополнительные пакеты; Vue Router 5 приносит ненужные возможности автоматической маршрутизации. Согласованные версии не менять ради успешной установки. До генерации locks проверить наличие релизов, peer constraints и совместимость; при проблеме остановить задачу и согласовать замену. Полные image tags и platform manifest digests разрешить из registry на этапе реализации, не выдумывать digest сейчас. Python/Node runtime images — Debian slim; uv executable копируется из образа uv фиксированной версии. Оба API и worker используют runtime без dev-зависимостей.

### 2. Технические HTTP-контракты и frontend

API предоставляют только `GET /health/live`, `GET /health/ready` и стандартные OpenAPI/docs. Ответы и коды определены в `service-runtime`; строка `identity|salon` в примерах означает фактическое имя одного сервиса, не буквальную строку с разделителем.

Live не делает внешних запросов. Ready выполняет `SELECT 1` в собственной базе через синхронный engine; единый deadline 3 секунды охватывает ожидание pool, соединение и запрос вместе, а не по 3 секунды на этап. Остаток бюджета передаётся ожиданию общего пула слотов и дочернему SQL probe; его общий timeout ограничивает pool/connect/query вместе. Внутренние таймауты SQLAlchemy/libpq/SQL — дополнительные предохранители и не складываются в отдельные бюджеты. Блокирующий probe не выполняется в event loop, число одновременно выполняемых probes ограничено, соединения после таймаута закрываются/инвалидируются, чтобы зависшие проверки не накапливались. Ошибки классифицируются, публичный ответ не содержит исключение или DSN. Измерение monotonic clock в тестах допускает только 0,2 секунды накладных расходов HTTP сверх бюджета; параллельный live отвечает не более чем за 1 секунду. Проверить отдельно исчерпание pool, зависшее установление соединения и зависший SQL, а не только мгновенный connection refused. Redis влияет на состояние worker, а не на ready API. Миграционная готовность обеспечивается порядком запуска, не созданием схем в lifespan. Альтернатива — всегда успешный health — не обнаруживает неверные credentials и отказ БД.

Реализация deadline: каждый синхронный SQLAlchemy/Psycopg probe выполняется в отдельном дочернем процессе под ограниченным пулом из двух слотов. Родитель считает единый monotonic deadline от начала ожидания слота до завершения SQL и при timeout завершает и собирает дочерний процесс; ОС закрывает соединение даже при зависшем libpq. Это позволяет не накапливать зависшие потоки. Внешний deadline включает запуск интерпретатора; внутренние pool/connect/statement timeouts — дополнительные предохранители, не отдельные бюджеты. Credentials контейнера задаются окружением; родитель передаёт уже проверенные поля URL дочернему probe через stdin, без повторного импорта settings и без argv/stdout/stderr.

Лимит — не более двух выполняемых probes на процесс API; новые запросы при занятом лимите также получают 503 в общем бюджете. Тест повторяет зависшие ready и измеряет максимум активных probes, а после снятия отказа проверяет освобождение ресурсов и успешный ready. HTTP-допуск относится только к тестовому измерению, не увеличивает deadline доступа к БД.

Frontend: `src/main.js`, `App.vue`, явный router (`/` и catch-all), Pinia store состояния двух API, страница состояния и страница неизвестного пути. При открытии показать загрузку, затем результат каждого сервиса отдельно; кнопка повторной проверки обновляет оба результата. Fetch имеет конечный таймаут (5 секунд); статус 503 и ошибка сети отображаются как недоступность, без показа внутренних сообщений. Запросы идут на относительные `/api/identity/health/ready` и `/api/salon/health/ready`; CORS не требуется при одном origin. Не добавлять UI входа/клиентов/календаря.

Vite proxy и Nginx удаляют внешний service prefix. В Nginx API locations имеют приоритет перед SPA fallback, JSON 404 API не заменяется index.html. Не-API пути отдают SPA, assets статической сборки — существующие файлы (несуществующий asset — 404). Upstreams используют shared zone и `server identity:8000 resolve` / `server salon:8000 resolve`, Docker DNS `resolver 127.0.0.11 valid=5s` и конечный resolver timeout. Согласованный Nginx поддерживает динамическое разрешение upstream; статическое разрешение только при старте отвергнуто, поскольку recreate меняет IP. Проверка: пересоздать один API с подтверждённым новым IP; Nginx без перезапуска снова возвращает его health не позже 30 секунд, второй API остаётся доступным. В production frontend — отдельный multi-stage image: Node только для build, Nginx для serving. Не запускать Vite в runtime.

### 3. Окружение и секреты

Один корневой `.env.example` описывает `POSTGRES_ADMIN_USER`, `POSTGRES_ADMIN_PASSWORD`, `IDENTITY_DB_PASSWORD`, `SALON_DB_PASSWORD`, `CELERY_BROKER_URL` и `PRODUCTION_HTTP_PORT` (по умолчанию 8080). Пароль каждого сервиса задаётся один раз в сыром виде; отдельные дублирующие `IDENTITY_DATABASE_URL`/`SALON_DATABASE_URL` не вводятся. Имена баз/пользователей фиксированы. Локально host БД — 127.0.0.1, порт 5432, broker URL — redis://127.0.0.1:6379/0. Settings строит URL через SQLAlchemy URL.create из отдельных полей, без строковой конкатенации и ручного percent-encoding. Compose передаёт тот же сырой пароль bootstrap и соответствующему сервису, меняя только адрес на postgres:5432. README документирует single-quoted значения .env для символов @, /, %, # и $, без shell source/export файла. Примеры — явно тестовые значения, требующие замены.

Обычный API/миграционный запуск получает DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD; в терминале отсутствующие поля адреса/имени имеют указанные выше фиксированные defaults, пароль берётся только из собственного *_DB_PASSWORD корневого .env. Одноимённые process env поля имеют приоритет над файлом. Альтернативный явно переданный process env DATABASE_URL полностью заменяет режим отдельных полей и чтение пароля из файла; одновременный DATABASE_URL и явные DB_* process env поля отклоняются как неоднозначные. Этот override нужен для отдельного тестового подключения, не является вторым обязательным паролем в .env. Settings читает файл по пути относительно проекта независимо от cwd, выбирает только собственные поля; все значения файла не экспортируются в process env и не выводятся. Worker читает только CELERY_BROKER_URL и настройки worker, не требует конфигурации БД и не открывает её. В production Compose передаёт каждому процессу минимальный environment с host postgres/redis и только собственным сырым паролем. API не получает admin password или credentials другого сервиса. Пароли не попадают в Dockerfile/build args.

Валидация обязательных значений, допустимых схем URL (`postgresql+psycopg`, `redis`) и портов происходит до подключения. Settings secrets и ошибки конфигурации редактируются так, чтобы не печатать входное значение; raw ValidationError и connection exceptions не логируются. Альтернатива `env_file: .env` для всех контейнеров отвергнута из-за передачи чужих секретов.

### 4. PostgreSQL, Redis и миграции

`infra/postgres/` содержит bootstrap-инициализацию нового volume: базы identity/salon, пользователи identity_app/salon_app с разными паролями, без superuser/CREATEDB/CREATEROLE; отзыв PUBLIC CONNECT от сервисных и служебных баз и прав PUBLIC на схемы, выдача каждому пользователю CONNECT и schema rights только собственной БД. Проверить обе стороны изоляции и запрет подключения к postgres/template1. Административный пользователь существует только для инфраструктуры и backup. Безопасное quoting через psql-параметры, не конкатенацию секретов в SQL.

Volume инициализируется один раз; restart не сбрасывает данные или пароли. Изменение bootstrap env не меняет существующий volume: README прямо описывает это ограничение и необходимость отдельной процедуры смены credentials. Один экземпляр PostgreSQL экономит ресурсы; одна общая БД нарушила бы границы сервисов и отклонена.

У каждого сервиса Alembic и начальная пустая revision с собственной цепочкой; только служебная alembic_version, без бизнес-таблиц. Локально выполнить `uv run alembic upgrade head` в каждом сервисе. В production отдельные одноразовые `identity-migrate` и `salon-migrate` используют свои application images/credentials и зависят только от healthy PostgreSQL, без зависимости друг от друга. API зависит от успешной миграции своего сервиса, worker — salon-migrate и healthy Redis. Неуспешная identity-migrate блокирует только identity: salon и worker могут стартовать; проверять состояние каждого контейнера, поскольку общий compose up при этом может вернуть ошибку. Приложения никогда не применяют миграции при старте. Deployment operator запускает единственный migration job для каждого сервиса; несколько concurrent deployments не входят в каркас.

Redis в отдельном контейнере с проверкой PING; не публикуется наружу в production, локально порт только loopback. Его назначение — только брокер, result backend отключён. В production включить AOF и отдельный persistent volume брокера; это не гарантирует exactly-once и не вводит бизнес-задач. Не добавлять Redis auth библиотеки или публичный доступ; внешние ACL/TLS — отдельная эксплуатационная работа при изменении топологии.

### 5. Worker без прикладных задач

`app/worker.py` в salon создаёт Celery app, очередь `salon`, hostname `salon@%h`, JSON serialization, UTC, broker retry on startup с ограниченным количеством повторов (10). Не autodiscover отсутствующие задачи и не регистрировать техническую task специально для каркаса. Повторная доставка будущих business tasks, их retry/idempotency определяются в соответствующем изменении. На этом этапе Celery inspect ping подтверждает реальный round-trip через брокер; eager-тест такого доказательства не даёт.

Worker запускается отдельным процессом, а в production отдельным контейнером на том же image salon с другой command. Healthcheck адресует имя конкретного worker и требует pong в пределах 10 секунд; ping соседнего окружения не считается успехом. Приложения сохраняют стандартные встроенные задачи Celery — это не business tasks. Beat и result backend отсутствуют.

### 6. Интерфейс команд и запуск

Все команды ниже — проектируемый интерфейс, рабочими они станут после реализации. До locked-установки проверить/подготовить Python 3.13.16, Node 24.21.0 с bundled npm, uv 0.12.24, Bash и работающие Docker/Compose; README обязан дать команды установки/выбора версий и проверки PATH/daemon. Имеющиеся несовпадающие host-версии не подменяют согласованные. Корневой .env читается settings/Compose, вручную экспортировать весь файл не нужно.

| Каталог | Команда | Назначение |
| --- | --- | --- |
| корень | `docker compose -f compose.dev.yaml up -d postgres redis` | только инфраструктура, healthchecks и PostgreSQL volume |
| каждый backend/services/<service> | `uv sync --locked` | зависимости включая dev |
| каждый сервис | `uv run alembic upgrade head` | явная миграция собственной БД |
| identity | `uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8001` | API |
| salon | `uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8002` | API |
| salon | `uv run celery -A app.worker:celery_app worker --queues salon --hostname 'salon@%h' --loglevel INFO` | отдельный worker |
| salon | `uv run celery -A app.worker:celery_app inspect ping --destination 'salon@<hostname>' --timeout 10` | ручная проверка worker, hostname из startup/README |
| frontend | `npm ci`, `npm run dev` | Vite 127.0.0.1:5173, strictPort |
| frontend | `npm run build` | production bundle |
| корень | `./scripts/check.sh` | обычные проверки, без Docker/Playwright |
| корень | `./scripts/smoke-local.sh --project <dev-project>` | проверка уже запущенного явно выбранного локального окружения |
| корень | `docker compose -f compose.prod.yaml up -d --build` | полный стек, миграции автоматически отдельными jobs |
| корень | `./scripts/smoke-prod.sh --project <prod-project>` | проверка уже запущенного явно выбранного production Compose |

Compose development и production имеют разные project names по умолчанию, чтобы не переиспользовать volumes друг друга. Smoke scripts не запускают стек и не устанавливают зависимости; ждут не более 120 секунд и возвращают ненулевой код при любом неподтверждённом критерии. Для проверки в третьем изолированном окружении документировать `COMPOSE_PROJECT_NAME` и иной loopback HTTP-порт. Не hardcode container names. API слушает 0.0.0.0:8000 внутри production контейнера, host-порты API не публикуются; Nginx маршрутизирует по Compose service DNS.

Production readiness: PostgreSQL pg_isready и проверка миграциями действующих credentials; Redis PING; API собственный ready HTTP; worker адресованный ping; Nginx служебный location `/health/live` плюс smoke двух upstream. Healthy Nginx означает живой serving-процесс, а не обязательную доступность всех upstream. Для HTTP healthchecks backend использовать стандартную библиотеку Python, для Nginx — доступный в выбранном Alpine image инструмент; не добавлять curl как новую библиотеку приложения.

Контексты сборки: каждый backend/services/<service>/ отдельно, frontend/ отдельно. В каждом .dockerignore исключить .env и варианты (включая вложенные), .venv, node_modules, dist, caches, backups/dumps и .git. Runtime COPY — явный allowlist: app, migrations, alembic.ini, manifests/locks и построенное в builder окружение; frontend runtime получает только dist и Nginx config. Не COPY всего checkout. Установка runtime в builder — locked без dev; entrypoints/health/migration/smoke вызывают непосредственно python/uvicorn/celery/alembic из .venv/bin (PATH), без uv run и скрытой sync. Проверить сборку с тестовыми секрет-маркерами и host .venv/node_modules в контексте: ни секреты в слоях, ни host-зависимости в образ не попадают; runtime не содержит pytest/httpx и не скачивает пакеты.

До полного production Compose runnable стенд для routing-тестов собирается Docker CLI в изолированной тестовой сети с уже healthy тестовым PostgreSQL: два API и frontend на стандартной конфигурации Nginx. Затем тест фиксирует неверный API route и проверяет исправление конфигурации. Это временный тестовый запуск, не новый режим продукта; данные/volumes не удаляются. Готовые routing-тесты повторяются на полном Compose после его создания.

### 7. Проверки и критерии приёмки

Сначала написать тесты конкретных контрактов и зафиксировать ожидаемое падение (отсутствие app/endpoint, неверный status или отсутствующее UI-состояние), затем реализовать их; не считать ошибку установки зависимости красным тестом поведения. Не писать snapshot-тесты пустых manifests. Для интеграционных сценариев сначала написать assertions, затем подготовить минимальный работоспособный тестовый стенд: healthy PostgreSQL/Redis до проверки grants и собираемые/запускаемые образы до проверки production-маршрутов. Только после этого фиксировать RED конкретного отсутствующего поведения и GREEN реализации. Написание проверок не требует их запуска до создания стенда; command not found, отсутствие Compose-файла или случайный connection refused — недоступная проверка, не RED контракта.

Обычная команда — Bash-оркестратор `scripts/check.sh`, определяющий корень по собственному пути, собирающий статусы и продолжающий независимые проверки. Набор: в каждом сервисе `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app`; во frontend `npm run lint`, `npm run test -- --run`, `npm run build`. Внутри оркестратора установить `UV_NO_SYNC=1`, выполнить preflight существующих окружений и инструментов: иначе uv run мог бы неявно устанавливать зависимости. Не использовать npx с автоматическим скачиванием. Ненулевой итог для FAIL/NOT RUN; не менять manifests/locks и не скачивать инструменты автоматически. Проверить поведение самого оркестратора при отсутствии инструмента и при FAIL через stdlib subprocess/тестовый PATH, без новых test frameworks.

| Capability / сценарии | Доказательство |
| --- | --- |
| service-runtime: HTTP, настройки и secrets | pytest + TestClient, подмена probe БД, захват логов, конечные timeout-тесты |
| service-runtime: frontend состояния и неизвестный маршрут | Vitest, jsdom, Vue Test Utils, настоящий router/store, подменённый fetch |
| service-runtime: независимость процессов и worker | smoke-local, остановка одного API в тестовом окружении; реальный inspect ping/active_queues |
| data-infrastructure: свои/чужие БД и привилегии | backend/tests с psycopg, явный opt-in, реальный PostgreSQL; rollback тестовых транзакций |
| data-infrastructure: повторные миграции/сохранность/backup | отдельное disposable окружение, контрольные записи и revision, restart/restore без удаления volume |
| project-launch: чистая locked-установка, порты | установка по README и сверка locks, занятой порт, smoke-local |
| project-launch: production/routes/migrations | compose config/build/up, smoke-prod, искусственный отказ миграции/БД в отдельном окружении |
| project-quality: оркестратор и запрет Playwright | тесты exit codes/NOT RUN и аудит транзитивно вызываемых scripts/hooks |
| project-guidance: документация и инструкции | повторение README, git check-ignore, ревью таблицы сохранённых правил, strict OpenSpec validate |

`backend/tests/` — явные инфраструктурные проверки, не pytest discovery ordinary services. Host-runner: из корня `UV_NO_SYNC=1 uv run --project backend/services/salon pytest backend/tests`, только с BOOTSTRAP_TEST_ENV=1, TEST_COMPOSE_PROJECT (префикс sunrise-test-) и отдельными TEST_IDENTITY_DATABASE_URL / TEST_SALON_DATABASE_URL. Без любого из этих значений — отказ до соединения; обычный .env не используется как fallback. Preflight Docker CLI сверяет project labels, тестовый volume и опубликованный loopback PostgreSQL-порт с указанными URL; current_database/current_user сверяются после соединения. Это runner локального тестового PostgreSQL, не production с неопубликованным портом. Контрольные записи/отказы/backup разрешены только в подтверждённом новом тестовом project; изменения откатываются или остаются только в нём, scripts не очищают данные. Обычные API-тесты заменяют только границу SQL-проверки, реальные SQL grants проверяются отдельно.

Smoke-local и smoke-prod требуют явного --project <name> и worker destination из данного окружения, сверяют Compose labels; не угадывают target по работающему localhost. Local smoke использует установленные service environments (UV_NO_SYNC=1), host URL и опубликованный порт выбранного dev-project. Production smoke использует только Bash/Docker CLI на хосте: compose -p <name> -f compose.prod.yaml exec -T запускает прямой python в salon для stdlib urllib HTTP к frontend:80, в каждом API-контейнере Psycopg проверяет postgres:5432 с собственными credentials, а runtime Celery внутри worker проверяет адресованный worker. Скрипт передаёт read-only probe через stdin, не монтирует/устанавливает pytest/httpx/backend/tests, не вызывает uv и не передаёт чужие пароли API. Docker CLI отдельно проверяет labels, health, migration exits и публикации портов. Оба smoke сверяют current_database/current_user и ожидаемые endpoints; производственные probes только читают данные/проверяют отклоняемые подключения. Ошибочный project/порт/база и соседний dev-стек дают ненулевой код, а не PASS чужого окружения. Мутабельные production acceptance-сценарии выполняются отдельно в project sunrise-test-* с защитой и восстановлением процессов в finally.

Полная приёмка требует обычные проверки, фактический локальный запуск, build/up полного production, HTTP/worker/изоляцию БД, restart и backup/restore. Недоступный Docker или версия — незавершённая задача, а не разрешение пропустить критерий. Playwright и Vitest browser mode не входят ни в один путь; CI не требуется создавать, но если добавится позже, обычный pipeline сохраняет этот запрет.

### 8. Инструкции и ревью

README описывает фактические команды, host/container переменные, миграционный порядок, безопасную остановку (`stop`, без удаления volumes), ограничения изменения env существующего PostgreSQL, backup/restore и отсутствие команды владельца. .gitignore дополняется node_modules, frontend/dist, env-вариантами и backups; сохранить исключение для `.env.example` и отслеживаемость locks.

На этапе планирования AGENTS.md не редактировался; при реализации обновлены фактические команды и устранены повторы с сохранением правил. Сохраняются все шесть разделов. Разнести сведения: обзор архитектуры в «О проекте», рабочие команды в «Команды», пути в «Структура», точные доменные инварианты в «Соглашения», порядок работы/ревью/проверок в «Как здесь работают», ограничения разрешений в «Границы». Повторы заменять ссылками внутри файла, без изменения смысла. Для Playwright оставить одну полную норму в «Границы» и ссылки из команд/проверок. Доменные правила пока остаются полностью в AGENTS.md; после будущего переноса в main specs ссылка должна указывать реальную спецификацию и сохранять ограничения.

Контроль сохранности охватывает MVP/роли, доступ мастера по принадлежности и историю только к себе, запросы с подтверждением, исключительные права владельца, CLI без перезаписи/без публичной регистрации, passwords, UTC+3/UTC, запрет конкурентных пересечений, владение БД, согласование отсутствующих правил/зависимостей, миграции, идемпотентность будущих задач, запреты удаления данных и неразрешённого production/Playwright.

Порядок ревью: требования/сценарии → тесты и доказательства red/green → код → область diff и отсутствие расширения MVP. Отчёт: краткое описание результата, таблица `команда | рабочий каталог | PASS/FAIL/NOT RUN | причина и влияние`, затем неподтверждённые критерии. Целевые команды заменять фактическими только после проверки; отложенный `create-owner` остаётся явно будущим этапом.

## Risks / Trade-offs

- [Согласованные версии/образ могут отсутствовать или не разрешаться совместно] → проверить перед настройкой; согласовать замену, не использовать latest и не подменять версии.
- [Host Python/Node отличаются, uv отсутствует] → установить выбранные инструменты только при реализации с необходимыми разрешениями; не использовать текущие версии как доказательство совместимости.
- [Readiness таймауты и thread pool] → ограничить pool/connect/query суммарным бюджетом, проверить отказ и таймаут; не блокировать live.
- [Отзыв PUBLIC CONNECT может быть пропущен] → проверить отрицательные соединения обоих пользователей к чужой и служебным БД, а не только различие DATABASE_URL.
- [Несколько Compose проектов/worker имён] → разные project names/volumes; адресовать конкретный worker, не принимать любой pong.
- [Перезапуск не обновляет init env] → описать в README; не пересоздавать volume для смены пароля.
- [Тестовая копия backup содержит секреты/данные] → отдельный gitignored каталог backups с ограниченными правами; не печатать credentials и не коммитить dump.
- [Production-конфигурация пока без публичного TLS] → loopback-публикация 8080 для локальной приёмки; реальный host/domain/TLS задаются отдельной эксплуатационной задачей.
- [Сокращение инструкций может удалить бизнес-правило] → семантический checklist сохранности и проверка diff после обновления AGENTS.md.

## Migration Plan

1. Проверить доступность релизов и подготовить согласованный toolchain; затем создать manifests/locks, приложения и тесты, подтвердить ordinary checks. Установка инструментов — только на этапе реализации.
2. В новом dev volume безопасно создать БД/пользователей, применить две начальные Alembic revisions. Повторить upgrade и подтвердить изоляцию.
3. Запустить host-процессы, выполнить локальные smoke и отказные сценарии.
4. Собрать и поднять полный production Compose в отдельном локальном project; migration jobs перед API/worker, затем smoke-prod и проверка отказа миграций.
5. Проверить restart PostgreSQL и dump/restore обеих БД в третье изолированное окружение. Использовать `pg_dump` custom format, bootstrap новых ролей, `pg_restore --no-owner --no-acl` под соответствующей ролью с повторной проверкой grants. Исходные базы не перезаписываются; административные credentials не передаются приложениям.
6. Обновить README/AGENTS.md фактическими командами, проверить документацию, выполнить ревью и финальный отчёт. После отдельного завершения реализации синхронизировать main specs и архивировать изменение соответствующими навыками.

Rollback каркаса: остановить процессы/Compose и вернуть код/конфигурацию к предыдущей версии; volumes и backups сохранить. Не выполнять автоматический downgrade, DROP DATABASE или `down -v`. В реальное production это изменение не разворачивается.

## Assumptions

- Linux/WSL, Bash, доступный Docker daemon и Compose с поддержкой service_healthy/service_completed_successfully; Compose 5.3.1 найден как host-инструмент, но доступ daemon ещё не проверен.
- Две БД используют UTF-8; клиентские соединения нормализуют время к UTC. Бизнес-схем и календарного поведения сейчас нет.
- Worker принадлежит пакету salon, но это не назначает ему будущие business tasks автоматически.
- Ordinary checks автономны после установки; инфраструктурные сценарии требуют отдельного запуска и входят в приёмку.
- Пример окружения не является безопасной готовой production-конфигурацией секретов; пароли нужно заменить перед запуском.

## Open Questions

Эти вопросы не блокируют требования и задачи каркаса и решаются отдельными изменениями:

- Как устроены сессии, смена пароля и отзыв доступа, восстановление доступа и модель первого владельца? Влияет на будущий identity, не на technical endpoints.
- Какие доменные API/матрица прав, статусы записей/запросов, длительности и смежность интервалов? Влияет на будущие CRM-спецификации.
- Какие business tasks нужны Celery и каковы retry/idempotency? Worker каркаса не назначает их.
- Каковы production-домен, TLS, место хранения backup и RPO/RTO? Влияет на реальное развёртывание, не на проверяемый loopback Compose и процедуру тестового восстановления.
- Какую точную версию Playwright использовать при явном запросе e2e? Не влияет на ordinary checks и не разрешает запуск сейчас.

При реализации image digests и npm bundled version проверены и записаны в docs/bootstrap-validation.md; runtime-библиотеки компилируются в bytecode при locked build, чтобы запуск SQL probe укладывался в deadline. Это технические проверки согласованных платформ, не открытые продуктовые решения. Любая несовместимость требует согласования и обновления артефактов до продолжения.
