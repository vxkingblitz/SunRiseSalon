# project-launch Specification

## Purpose

Определяет воспроизводимую установку зависимостей, локальный запуск из терминала и полный контейнерный запуск каркаса со статическим фронтендом.

## Requirements

### Requirement: Воспроизводимые зависимости и образы
Проект SHALL фиксировать согласованные версии платформ, прямых библиотек и инструментов из design.md, отдельные `pyproject.toml` и `uv.lock` каждого сервиса, `package.json` и `package-lock.json` фронтенда. Docker-образы SHALL использовать полные версии и digest, MUST NOT использовать `latest`. Установка из lock-файлов MUST NOT изменять их; недоступная или несовместимая версия требует согласования замены.

#### Scenario: Повторяемая установка
- **WHEN** в чистом checkout выполнены `uv sync --locked` в обоих сервисах и `npm ci` во frontend при согласованных Python/Node/uv
- **THEN** зависимости устанавливаются, контрольные суммы lock-файлов остаются прежними и прямые версии соответствуют design.md

#### Scenario: Рассинхронизация lock-файла
- **WHEN** manifest изменён без обновления соответствующего lock-файла
- **THEN** locked-установка завершается ненулевым кодом, не подбирая новые версии автоматически

#### Scenario: Подготовка инструментов до установки
- **WHEN** uv отсутствует или Python/Node отличаются от согласованных версий и разработчик следует разделу предварительной подготовки README
- **THEN** до locked-установки выбран согласованный toolchain, команды проверки версий и PATH подтверждают его, Docker daemon/Compose проверены; несовпадающий инструмент не используется молча

### Requirement: Изолированная сборка и автономный runtime
Сборка SHALL использовать отдельные контексты сервисов и фронтенда, явные списки копируемых файлов и исключения секретов, host-зависимостей, кэшей и backups. Runtime SHALL содержать только runtime-зависимости, MUST NOT содержать секреты в слоях или неявно устанавливать dev-зависимости при запуске, health, миграциях и smoke.

#### Scenario: Сборка из загрязнённого checkout
- **WHEN** в контекстах присутствуют тестовые .env-маркеры, host .venv/node_modules и backups, затем образы собраны и их слои проверены
- **THEN** маркеры/backup и host-зависимости отсутствуют в слоях, runtime не содержит pytest/httpx, запуск/health/миграции/smoke работают без скачивания пакетов

### Requirement: Локальная инфраструктура и процессы
Из корня `docker compose -f compose.dev.yaml up -d postgres redis` SHALL запускать только PostgreSQL и Redis. После подготовки окружения и миграций API и frontend SHALL запускаться из терминала: identity на `127.0.0.1:8001`, salon на `127.0.0.1:8002`, Vite на `127.0.0.1:5173`, инфраструктура на `127.0.0.1:5432` и `127.0.0.1:6379`; worker SHALL запускаться отдельной терминальной командой. Команды SHALL завершаться явной ошибкой при занятом порте, без автоматического выбора другого.

#### Scenario: Локальный запуск по документации
- **WHEN** разработчик выполняет README от установки до запуска двух API, frontend и worker
- **THEN** два инфраструктурных контейнера готовы, приложения работают отдельными host-процессами на указанных портах, а worker отвечает через Redis

#### Scenario: Порт фронтенда занят
- **WHEN** другой процесс уже слушает 5173 и выполнен `npm run dev`
- **THEN** Vite завершается с ошибкой занятого порта и не запускается на 5174

### Requirement: Полный production Compose
После подготовки `.env` команда `docker compose -f compose.prod.yaml up -d --build` SHALL собирать и запускать identity, salon, frontend/Nginx, отдельный TLS proxy/Nginx, PostgreSQL, Redis, отдельный Celery worker, Prometheus и Grafana без Python/Node на хосте. Сервисы миграций SHALL завершаться успешно до запуска соответствующего API и worker. Proxy SHALL публиковать только loopback HTTP 8080 и HTTPS 8443, Prometheus и Grafana — только loopback 9090 и 3000; порты SHALL переопределяться окружением. Frontend, БД, Redis и API MUST NOT публиковать порты хоста. Готовность SHALL проверяться у инфраструктуры, двух API, обоих Nginx, worker, Prometheus и Grafana. Мониторинг MUST NOT блокировать запуск API и worker.

#### Scenario: Подъём всего стека
- **WHEN** в локальном изолированном окружении выполнена production-команда с валидным `.env`
- **THEN** миграции завершены с кодом 0, все длительно работающие сервисы здоровы, frontend и оба API доступны через HTTPS proxy на 8443, HTTP 8080 перенаправляет на HTTPS, Prometheus и Grafana доступны на loopback, а Vite dev server и Beat отсутствуют

#### Scenario: Миграция завершилась ошибкой
- **WHEN** миграция identity или salon завершилась ненулевым кодом
- **THEN** соответствующий API, а для salon также worker, не стартуют, и ошибка видна в состоянии Compose

#### Scenario: Независимость миграционных цепочек
- **WHEN** в новом тестовом project identity-migrate завершается ошибкой при доступной БД salon и успешной salon-migrate
- **THEN** identity не стартует, но salon и worker могут быть запущены и проходят собственные проверки; salon-migrate не зависит от identity-migrate

### Requirement: Маршрутизация фронтенда и API
Vite локально и Nginx в production SHALL маршрутизировать `/api/identity/` и `/api/salon/` в соответствующие API с удалением внешнего префикса. Nginx SHALL выдавать статический frontend и SPA fallback для не-API маршрутов; неизвестный API-путь MUST NOT возвращать `index.html`.

#### Scenario: Проверка готовности через общий origin
- **WHEN** выполнен GET `/api/identity/health/ready` или `/api/salon/health/ready` через Vite либо Nginx
- **THEN** возвращается JSON и HTTP-статус соответствующего сервиса, включая HTTP 503 при неготовности

#### Scenario: Неизвестный API и прямое открытие SPA
- **WHEN** запрошены `/api/identity/not-found` и не-API маршрут `/unknown-page` через Nginx
- **THEN** первый ответ — API HTTP 404 JSON, второй загружает SPA и показывает экран неизвестного маршрута Vue Router

#### Scenario: Новый адрес пересозданного API
- **WHEN** в тестовом production-project один API пересоздан с подтверждённым новым IP и без перезапуска Nginx
- **THEN** Nginx снова возвращает успешный health этого API в пределах 30 секунд после его готовности, а второй API остаётся доступным
