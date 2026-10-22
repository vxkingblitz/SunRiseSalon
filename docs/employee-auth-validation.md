# Вход, сотрудники и записи мастера — проверка 2026-10-22

Реализованы серверная авторизация сотрудников и русские Vue-экраны входа, закрытой регистрации владельцем, списка пользователей, смены/сброса пароля и просмотра записей. Админ не создаёт сотрудников, мастер получает только свои записи. Первый владелец и восстановление — интерактивные CLI. Сессии 12 часов, выход отзывает текущую, смена/сброс/восстановление — все сессии пользователя. Новых зависимостей, ролей, клиентских кабинетов и изменяющего API записей нет.

## Окружение и границы

Python 3.13.16, uv 0.12.24, Node 24.21.0/npm 11.19.0; зависимости из существующих locks. Существующие .venv ссылались на удалённый /tmp runtime; инструменты восстановлены по README, prometheus-client 0.22.1 доустановлен `uv sync --locked`. Sandbox не разрешал DNS/Docker и мешал TestClient; сетевые установки, Docker и backend pytest выполнены с разрешённым доступом вне sandbox. Это были ограничения инструментов, не RED бизнес-контрактов.

До работы Git был чист. Реальные .env, старые архивы, зависимости и согласованные версии не изменялись. Использован новый `sunrise-test-employees-20261022`: до создания проверено отсутствие его volumes/контейнеров. Guard подтвердил project/service labels, healthy PostgreSQL, project-scoped volume и опубликованный loopback-порт. Secrets тестового стенда находятся только в защищённом `/tmp/sunrise-employees.env` (0600), не в репозитории. Все пользователи/клиенты синтетические. PostgreSQL extension не добавлялся: GiST использует встроенные int8range/tstzrange.

Production-конфигурация проверена локально на HTTP 18080, HTTPS 18443, Prometheus 19090, Grafana 13000. Для host SQL tests временно использован PostgreSQL 15432, затем для host API/Vite/worker — 5432 и Redis 6379. После host-проверки публикации PostgreSQL/Redis удалены возвратом к исходной production Compose; данные и volumes сохранены. Host-процессы остановлены в finally. При тесте отказа identity контейнер восстановлен в finally. Реальный production не развёртывался.

## RED → GREEN

| Контракт | Подтверждённый RED | GREEN |
| --- | --- | --- |
| identity | `pytest tests/test_employees.py::test_authentication_contract_exists -q`: /auth/me вернул 404 вместо 401 до реализации | 11 новых тестов входа, ролей, сессий, хешей и CLI; весь identity — 33 PASS |
| salon | `pytest tests/test_appointments.py::test_appointment_contract_exists -q`: /appointments вернул 404 вместо 401 | 5 новых тестов списка/карточки, UTC+3, прав и отказа identity; весь salon — 51 PASS |
| PostgreSQL | На healthy новом стенде после *_0001: test_appointment_constraints — UndefinedTable master_refs (2 FAIL, 2 SKIP) | После *_0002: ограничения интервалов и конкуренции PASS; SQL-набор — 16 PASS, 2 SKIP |
| frontend | `npm run test -- --run tests/employees.test.js`: 12 FAIL, новые маршруты отсутствовали | После реализации 17 PASS; после дополнительных проверок пагинации/паролей 20 PASS |

Промежуточные ошибки тестовых фикстур исправлены без изменения контрактов: runtime fixture сделана доступной новому модулю; HTTP-клиент HTTPS acceptance закрывается через собственный contextmanager вместо повторного __enter__; в тесте пагинации повторно найден DOM-элемент, заменённый состоянием загрузки. Первые попытки с отсутствующим runtime/пакетом не считались RED. Старая проверка OpenAPI «только health» и ожидаемые *_0001 обновлены вслед за согласованными domain specs и миграциями, с сохранением проверок технической независимости и изоляции.

## Проверки

Команды uv/npm ниже выполнялись с подготовленным PATH из README, UV_CACHE_DIR=/tmp/sunrise-uv-cache. Тестовые wrappers в /tmp только передавали credentials окружением и вызывали перечисленные команды; DSN/пароли не выводились. Проверки не устанавливают новые версии зависимостей.

| Команда | Рабочий каталог | PASS/FAIL/NOT RUN | Причина и влияние |
| --- | --- | --- | --- |
| `openspec validate employee-auth-and-master-appointments --strict` | корень | PASS | 3 новых и 2 изменённых capabilities; согласованные правила авторизации |
| `uv sync --locked` | каждый backend-сервис | PASS | Восстановлены существующие locked-окружения; manifests/locks сохранены |
| `npm ls --depth=0` | frontend | PASS | Установленные прямые зависимости совпадают с закреплёнными |
| `./scripts/check.sh` | корень | PASS | Identity 33, salon 51, frontend первоначально 17 тестов; Ruff check/format, mypy обоих, ESLint и build PASS |
| `npm run test -- --run` | frontend | PASS | Финально 20 тестов, включая пагинацию, смену и сброс пароля; status page сохранена |
| `npm run lint` | frontend | PASS | Финальный набор тестов и экранов |
| `ruff check backend/tests/test_appointment_constraints.py backend/tests/test_employee_runtime.py` и `ruff format --check` тех же файлов | корень | PASS | Отдельные opt-in интеграционные assertions также проверены |
| `uv run alembic upgrade head` | каждый backend-сервис | PASS | Новая схема и повторное применение, собственные *_0002 |
| `UV_NO_SYNC=1 uv run --project backend/services/salon pytest backend/tests -q` с настроенными TEST_* и HTTPS acceptance | корень | PASS | 18 PASS, 2 SKIP: salon assertions неприменимы к identity-параметру; роли, Secure-cookie, реальная introspection, отзыв сессий, отказ/восстановление identity |
| `uv run python -m app.cli create-owner` | identity | PASS | Интерактивный ввод логина/имени и двух скрытых паролей на тестовой БД; отсутствие echo подтверждено PTY-выводом |
| `create-owner` повторно и `recover-owner` | identity, unit/API fixtures | PASS | Повторный bootstrap не меняет владельца/пароль; recovery сохраняет id/логин, обновляет хеш через общий отзыв сессий |
| host `uvicorn --reload` двух API, `npm run dev`, отдельный Celery worker и `./scripts/smoke-local.sh --project sunrise-test-employees-20261022` | сервисы/frontend, smoke из корня | PASS | Собственные БД, live/ready напрямую и через Vite, адресованный pong salon@workpad, очередь salon; дополнительно вход через Vite и чтение обоих API |
| `docker compose --env-file /tmp/sunrise-employees.env -p sunrise-test-employees-20261022 -f compose.prod.yaml up -d --build --wait` | корень | PASS | Полный production-стек, все runtime-сервисы healthy, migration jobs exited/0 |
| `./scripts/smoke-prod.sh --project sunrise-test-employees-20261022` с параметрами тестового .env в process env | корень | PASS | БД/изолированные права, HTML/assets/SPA, OpenAPI, отказ анонимам, закрытый internal endpoint, worker, доверенный TLS/redirect, Prometheus/Grafana |
| `git diff --check` | корень | PASS | Нет whitespace-ошибок |
| `openspec validate --all --strict`, `openspec list --json` | корень | PASS | 10 main specs, 0 FAIL; все 5 delta specs синхронизированы, активных изменений нет |
| Playwright | — | NOT RUN | Пользователь не запрашивал; обычный набор его исключает, это не обязательный критерий этого изменения |

## Приёмка и эксплуатация

Подтверждены серверные роли, отсутствие чужих записей в списке и по id, подстановка master_id/X-Role/X-User-Id не расширяет доступ. UTC+3 проверен на границе суток. Реальная БД допускает смежные интервалы и запрещает пересечения одного мастера, включая две конкурирующие транзакции. Выход/изменение пароля проверены с повторным использованием старых cookies. Остановка identity даёт 503 в salon и после восстановления доступ возвращается.

Обязательных неподтверждённых критериев нет. Браузерная визуальная/e2e-приёмка не выполнялась; UI проверен Vitest и production-сборкой/HTTP smoke. На новой базе записи пусты: их создание, статусы, перенос/отмена, нормализованные клиенты/услуги и история завершённых визитов остаются будущими отдельными изменениями.

Точные команды установки, `create-owner`/`recover-owner`, миграций и обоих режимов запуска — [README](../README.md). Рабочие страницы: /login, /users, /users/new, /password, /appointments, /appointments/:id. До применения на существующих данных нужен backup; автоматических destructive downgrade и удаления volumes нет.

Изменение [архивировано](../openspec/changes/archive/2026-10-22-employee-auth-and-master-appointments/tasks.md) после обязательных PASS; все 13 задач закрыты. Три domain specs созданы, два infrastructure specs согласованно обновлены, остальные требования сохранены. Повторный create-owner проверен также внутри production-контейнера: «Владелец уже существует; данные сохранены». После финального smoke тестовые контейнеры остановлены командой Compose stop; PostgreSQL, Redis, сертификаты и volumes мониторинга сохранены. Автоматического удаления данных не выполнялось.
