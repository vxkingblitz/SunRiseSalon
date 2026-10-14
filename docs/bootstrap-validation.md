# Проверка bootstrap-project

## Задача 1.1 — доступность релизов

Проверено 2026-10-15 через официальные PyPI JSON API, npm registry, Node.js dist index, python.org, Docker Hub API и GHCR manifest API. Все согласованные релизы доступны. Node 24.21.0 содержит npm 11.19.0. Заявленные engine/peer constraints совместимы с выбранными прямыми версиями; транзитивную совместимость должна подтвердить установка в задаче 1.3.

| Registry | Пакет | Версия | Результат |
| --- | --- | --- | --- |
| pypi | fastapi | 0.143.0 | FOUND |
| pypi | uvicorn | 0.53.0 | FOUND |
| pypi | sqlalchemy | 2.0.54 | FOUND |
| pypi | alembic | 1.20.0 | FOUND |
| pypi | psycopg | 3.3.6 | FOUND |
| pypi | pydantic | 2.14.0 | FOUND |
| pypi | pydantic-settings | 2.15.0 | FOUND |
| pypi | celery | 5.6.3 | FOUND |
| pypi | pytest | 9.1.1 | FOUND |
| pypi | ruff | 0.16.10 | FOUND |
| pypi | mypy | 2.4.0 | FOUND |
| pypi | httpx | 0.28.1 | FOUND |
| pypi | uv | 0.12.24 | FOUND |
| npm | vue | 3.5.43 | FOUND |
| npm | vue-router | 4.6.4 | FOUND |
| npm | pinia | 3.0.4 | FOUND |
| npm | vite | 8.3.4 | FOUND |
| npm | @vitejs/plugin-vue | 6.0.9 | FOUND |
| npm | vitest | 5.0.3 | FOUND |
| npm | @vue/test-utils | 2.5.1 | FOUND |
| npm | jsdom | 30.1.2 | FOUND |
| npm | eslint | 10.12.0 | FOUND |
| npm | @eslint/js | 10.0.1 | FOUND |
| npm | eslint-plugin-vue | 10.11.1 | FOUND |
| npm | vue-eslint-parser | 10.4.1 | FOUND |
| npm | globals | 17.12.0 | FOUND |
| node | node | 24.21.0 | FOUND |
| python | python | 3.13.16 | FOUND |

Полные теги с digest manifest index (platform-specific manifests выбирает Docker):

- `python:3.13.16-slim-bookworm@sha256:a1165e272e578941b84abc79e4ab38a0305cd12803a5c4247979ac7655f4d641`
- `node:24.21.0-bookworm-slim@sha256:d6aa754f16b3197301076f047b5def2f02ea1dbbc2ca920407d46d7ec7f87b20`
- `postgres:17.11-bookworm@sha256:3645570cccdfa447589da9f57dd740faa29b30938e861289a5574b6ca6b03826`
- `redis:8.2.9-alpine3.22@sha256:5f2e6a105b2a8cc721911d5d29aadb032c25fe55b43e829e3d03413753ff47c2`
- `ghcr.io/astral-sh/uv:0.12.24@sha256:3af4716e991d6956a41e573eab705d0ee08500cd829ed30293eb8472f372c65a`
- `nginx:1.30.5-alpine3.24@sha256:0985e772fb9f729e6fa0980da05fca5d9c468e870eed43071545afa9d2e27d94`

Для Nginx выбран доступный Alpine 3.24; версия дистрибутива не была фиксирована в design.md. Согласованная версия Nginx сохранена. Optional peer dependencies (включая TypeScript и browser providers Vitest) не являются разрешением добавлять их в проект.

## Инструменты до установки

Bash и Docker Compose 5.3.1 доступны; Docker daemon 29.6.2 доступен с разрешением на socket. Исходный Python 3.14.4 и Node 24.18.0 не соответствуют плану; uv отсутствует. Приложения ещё не установлены.

Задача 1.2: во временном toolchain установлены и проверены uv 0.12.24, Python 3.13.16, Node 24.21.0 и npm 11.19.0; Bash 5.3.9. Команды подготовки записаны в README.

Задача 1.3: отдельные uv.lock разрешены и дважды установлены `uv sync --locked`; frontend дважды установлен `npm ci` (второй раз offline). Все три SHA-256 неизменны. Резолверы подтвердили совместимость. В npm lock нет Playwright/TypeScript.

Задача 1.4: на временных копиях изменение project version заставляет оба `uv sync --locked --offline` завершаться 1 с сообщением stale lockfile; несовпадение Vue вызывает `npm ci` exit 1 / Invalid lock. Копии locks и оригиналы сохранили SHA-256.

Задачи 2.1–2.3: RED в обоих сервисах — ModuleNotFoundError app до реализации; затем GREEN по 19 тестов в каждом (10.2 с): техническая HTTP-поверхность, settings/secrets, два зависших SQL/connect probes и исчерпание пула, ready ≤3.2 с, параллельный live ≤1 с, восстановление. TestClient требует запуска вне sandbox с ограничениями socketpair. Предупреждение Starlette о будущем переходе с httpx на httpx2 не мешает тестам; новая зависимость не добавлялась.

Задачи 3.1–3.3: Vitest RED — отсутствующий App.vue, GREEN — 5 тестов; `npm run lint`, `npm run test -- --run`, `npm run build` PASS (40 модулей). Vite proxy и 127.0.0.1:5173 strictPort настроены.

Задача 4.1: guard RED — отсутствующий scripts/test_target.py, GREEN — 9 unit-тестов (opt-in, URLs, project labels, health, port, volume). SQL assertions подготовлены отдельно в backend/tests. Задача 4.2: `docker compose -p sunrise-test-bootstrap-dev -f compose.dev.yaml config --quiet` PASS; идёт первый pull фиксированных образов.

Задачи 4.2–4.3: healthy минимальный project sunrise-test-bootstrap-dev, admin SQL подтвердил 0 сервисных ролей/баз, isolation suite RED (8 failures auth отсутствующих ролей). В новом sunrise-test-bootstrap-grants init отработал, GREEN 10 проверок собственных/чужих/служебных БД и CREATE ROLE/DATABASE. Сырые пароли содержат @ / % # $. Исправлена тестовая фикстура CREATE DATABASE: autocommit необходим для проверки прав, иначе PostgreSQL раньше возвращает ActiveSqlTransaction; ожидаемая InsufficientPrivilege сохранена. Исходный volume не удалён.

Задачи 4.4–6.4: миграции RED отсутствующего script_location → GREEN повторного upgrade обоих сервисов; host runner PASS 14. Worker RED отсутствующего app.worker → 4 unit PASS, реальный destination salon@workpad вернул pong, active_queues salon, registered пуст. Оркестратор RED отсутствующего check.sh → 3 unit PASS; общий check.sh все 11 PASS (19 identity, 35 salon, 5 frontend tests). Smoke guards RED/GREEN 3; отсутствие готовых API даёт FAIL. Полный smoke-local PASS sunrise-test-bootstrap-grants. Vite strictPort: exit 1 на занятом 5173. Отказ PostgreSQL: live 200/ready 503; отказ Redis: ready 200; реальные зависшие TCP connect и pg_sleep SQL: ready 503 за 3.024–3.025 с, live <1 с; все восстановлены. Остановка identity не нарушает salon live/OpenAPI. Volumes не удалялись.

Задачи 7.1–7.5: подготовлены production assertions (docs/production-acceptance.md) и runtime probes. Три независимых образа собраны на fixed tag+digest, scanner проверил 22 слоя без sentinel. CLI runtime API ready и прямые alembic upgrade PASS, pytest/httpx отсутствуют. Найден и исправлен runtime readiness: настройки передаются дочернему probe через stdin, библиотеки компилируются в bytecode при locked build. RED routing на стандартном Nginx: /unknown-page 404 вместо 200; GREEN после конфигурации: HTML/assets/SPA/API health/JSON 404/technical OpenAPI. nginx -t PASS. Compose config/topology PASS, minimal env и независимые jobs подтверждены. Полный sunrise-test-bootstrap-prod build/up --wait PASS, все сервисы healthy, migration jobs exited/0; smoke-prod с PATH только Bash/Docker PASS за 13 с. Отказ production БД при живом dev даёт smoke FAIL, live 200/ready 503, dev ready 200. Изменён IP identity 172.21.0.6 → 172.21.0.8, Nginx без перезапуска восстановил proxy за 3.251 с после ready; второй API доступен. Вспомогательный pull получил TLS timeout; тест продолжен с уже собранным локальным образом, исходные базы не изменялись.

Задачи 7.6–9.1: обе failure migration jobs exit 7 блокируют свои API/worker; отдельная цепочка salon/worker работает при identity failure (sunrise-test-bootstrap-gates-78851). Все процессы восстановлены; smoke-prod PASS 12 с. Контрольные строки/heads отдельно проверены read-only до/после restart; изменённые bootstrap env не меняют исходные пароли существующего volume. Dev/prod volumes различны. README pg_dump/pg_restore процедура выполнена: обе custom dumps в gitignored backups/bootstrap-acceptance-20261015 (umask 077), restore в sunrise-test-bootstrap-restore под собственными ролями с --no-owner --no-acl --single-transaction; smoke-prod восстановленной копии PASS 12 с, изоляция сохранена. Source/restore контрольные строки и heads совпадают по read-only SELECT, исходные БД не изменены. README обновлён фактическими командами; обе точные `uv run alembic upgrade head` повторены успешно.

## Итоговые проверки

Исходный `git status --short` был пуст: пользовательских правок не было. Изменение реализовано без замены согласованных версий и без добавления несогласованных зависимостей. Архивирование и развёртывание в реальное production не выполнялись.

| Команда | Рабочий каталог | Результат | Причина / влияние |
| --- | --- | --- | --- |
| `uv sync --locked` (повторно) | `backend/services/identity` | PASS | Python 3.13.16 / uv 0.12.24, SHA-256 lock неизменен |
| `uv sync --locked` (повторно) | `backend/services/salon` | PASS | Независимый lock, SHA-256 неизменен |
| `npm ci` (повторно, второй раз offline) | `frontend` | PASS | Node 24.21.0 / npm 11.19.0, SHA-256 lock неизменен |
| stale manifest → locked install на временной копии | `/tmp/sunrise-stale-*` | PASS | Оба uv и npm отклоняют рассинхронизацию, locks не меняются |
| `uv run pytest` | `backend/services/identity` | PASS | **20 тестов** |
| `uv run pytest` | `backend/services/salon` | PASS | **42 теста**, включая guard/оркестратор/smoke/worker |
| `uv run ruff check .` | Каждый backend-сервис | PASS | Без замечаний |
| `uv run ruff format --check .` | Каждый backend-сервис | PASS | Форматирование соответствует |
| `uv run mypy app` | Каждый backend-сервис | PASS | Строгая проверка собственного кода; Celery upstream не содержит typing metadata, узкий import-untyped ignore |
| `npm run lint` | `frontend` | PASS | ESLint без ошибок/предупреждений |
| `npm run test -- --run` | `frontend` | PASS | **5 тестов**, jsdom, Router/Pinia, подменённый fetch |
| `npm run build` | `frontend` | PASS | 40 модулей, production bundle |
| `./scripts/check.sh` | Корень; unit также проверяет другой cwd | PASS | Все 11 проверок, **67 ordinary tests**, без установки зависимостей |
| `UV_NO_SYNC=1 uv run --project backend/services/salon pytest backend/tests` с явными test-параметрами | Корень | PASS | **14 integration tests**, выбран sunrise-test-bootstrap-grants; без opt-in runner даёт exit 4 до соединения |
| `uv run alembic upgrade head` | Каждый backend-сервис | PASS | Первичный и повторный upgrade; только свой head |
| `docker compose -p sunrise-test-bootstrap-grants -f compose.dev.yaml up -d --wait postgres redis` | Корень | PASS | Healthy новый dev volume, raw пароли со спецсимволами |
| `./scripts/smoke-local.sh --project sunrise-test-bootstrap-grants` | Корень | PASS | Финальный HTTP/Vite/DB isolation/worker probe после последних правок |
| второй `npm run dev` при занятом 5173 | `frontend` | PASS | Ожидаемый exit 1, не выбирает 5174 |
| реальные local outage/hung connect/hung SQL probes | Корень, подтверждённый sunrise-test-* | PASS | PostgreSQL live 200/ready 503, Redis не влияет на ready; зависания ~3.024 с, live <1 с, восстановление в finally |
| `docker compose -p sunrise-test-bootstrap-prod -f compose.prod.yaml up -d --build --wait` | Корень | PASS | Финальные образы; все длительные сервисы healthy, jobs exited/0 |
| `PATH=/tmp/sunrise-docker-only ./scripts/smoke-prod.sh --project sunrise-test-bootstrap-prod` | Корень | PASS | Финальный запуск **14 с**; PATH содержит только Bash и Docker, host Python/Node не нужны |
| production fault acceptance: DB outage, API recreate/DNS, migration failures | Корень, sunrise-test-bootstrap-prod и sunrise-test-bootstrap-gates-78851 | PASS | Dev не маскирует отказ; proxy восстановился за 3.251 с с другим IP; обе migration gates и независимость цепочек проверены; всё восстановлено |
| restart / повторный up существующего PostgreSQL volume с изменённым init env | Тестовый production Compose | PASS | Исходные пароли, контрольные строки и heads сохранены; отдельный read-only SELECT до/после restart |
| README-процедура `pg_dump` / `pg_restore --no-owner --no-acl --single-transaction` | Корень; команды внутри PostgreSQL | PASS | Обе БД восстановлены в sunrise-test-bootstrap-restore; control rows/heads совпадают, исходные БД не менялись |
| `./scripts/smoke-prod.sh --project sunrise-test-bootstrap-restore` | Корень | PASS | Восстановленная копия, включая изоляцию, HTTP, worker; **12 с** |
| `python3 scripts/check_image_layers.py /tmp/sunrise-final-images.tar` после docker image save | Корень | PASS | **23 слоя** окончательных образов: нет синтетических секретов/backup/host-маркеров; runtime без pytest/httpx |
| аудит npm scripts/hooks, shell scripts и lock packages | Корень | PASS | Нет запуска Playwright, browser provider или CI/e2e hook |
| `openspec instructions specs/tasks --change bootstrap-project --json` | Корень | PASS | Правила и контекст присутствуют; 29 требований имеют WHEN/THEN-сценарии |
| `openspec validate bootstrap-project --strict` | Корень | PASS | Артефакты согласованы, npm bundled version и техническое решение deadline отражены |
| `git diff --check` / проверка ignore | Корень | PASS | Env/dumps/dependencies не попадают в diff, locks и .env.example доступны для Git |
| Playwright / browser e2e | — | NOT RUN | Исключён по прямому указанию пользователя; не входит в обязательную приёмку bootstrap |
| Реальное production-развёртывание | — | NOT RUN | Вне области изменения; production Compose проверен локально |

Недоступных обязательных проверок не осталось. Linux x86_64 — проверенная платформа. Ограничения sandbox для network/socketpair/Docker были сняты разрешёнными escalated-командами, проверки повторены успешно. При разработке исправлены ожидаемые RED и две ошибки инфраструктурных фикстур/подготовки (autocommit для CREATE DATABASE и ожидание startup); они не выданы за ошибки продукта или успешные тесты. Предупреждение upstream Starlette о будущем переходе с httpx на httpx2 не мешает текущим тестам; незапрошенная зависимость не добавлялась.

Ревью выполнено в порядке: требования и сценарии → RED/GREEN тесты и реальные acceptance proofs → код → область Git diff. Сохранены шесть разделов AGENTS и все доменные ограничения: роли/область мастера/подтверждение запросов/права владельца/CLI без перезаписи/пароли/UTC/пересечения/владение БД/миграции/идемпотентность/запреты удаления и неразрешённых запусков. Код ограничен bootstrap: нет auth, owner CLI, CRM-моделей, business tasks, Beat. .agents, LICENSE и OpenSpec archive не изменены.

После приёмки тестовые host-процессы и контейнеры остановлены, порты освобождены; базы, volumes, реальные тестовые dumps и образы сохранены. Удалены только собственные синтетические sentinel-файлы проверки сборки.
