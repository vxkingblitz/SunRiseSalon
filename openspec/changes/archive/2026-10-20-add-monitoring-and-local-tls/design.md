# Design

## Context

См. proposal.md. Сейчас frontend/Nginx завершает HTTP на 8080 и удаляет API prefixes; оба API имеют только live/ready, отдельные БД и процессы. Smoke проверяет восемь сервисов и допускает публикацию только frontend:80. ExactMatch использует отдельный TLS Nginx, prometheus-client==0.22.1, Prometheus v3.5.0, Grafana 12.1.1, provisioning и дополнительные экспортёры. Это наблюдаемые версии референса, не выбранные версии SunRiseSalon.

## Goals / Non-Goals

Цель — диагностировать HTTP двух API и воспроизводимо проверять локальный HTTPS production-топологии. Dev остаётся прежним: host API/Vite/worker и два инфраструктурных контейнера. Мониторинг включён в полный production Compose, не требует host Python/Node. Метрики worker, Redis, PostgreSQL, контейнеров, бизнес-данные и внешняя доставка оповещений исключены.

## Decisions

### 1. Отдельный TLS proxy

```mermaid
flowchart LR
  Browser[Браузер] -->|HTTP 8080: redirect / HTTPS 8443| Proxy[Nginx TLS proxy]
  Proxy --> Frontend[frontend / Nginx]
  Frontend --> Identity[identity API]
  Frontend --> Salon[salon API]
  Prometheus -->|/metrics :8000| Identity
  Prometheus -->|/metrics :8000| Salon
  Grafana --> Prometheus
```

Новый `proxy` в `infra/proxy/` использует существующий согласованный Nginx 1.30.5 с digest. HTTP 8080 и HTTPS 8443 привязаны к 127.0.0.1; `PRODUCTION_HTTP_PORT` сохраняется, добавляется `PRODUCTION_HTTPS_PORT`. Redirect 308 использует заданный HTTPS-порт, сохраняет path/query и фиксированный hostname localhost, не отражает произвольный Host. Frontend:80 становится внутренним. Proxy передаёт доверенный X-Forwarded-Proto=https и корректные Host/forwarded headers; входящие клиентские forwarded headers перезаписываются. Текущие API prefixes и SPA/assets остаются во frontend. Оба Nginx переопределяют Docker DNS для восстановления после recreate upstream; целевой предел — 30 секунд после готовности.

Альтернатива TLS внутри frontend уменьшает число контейнеров, но отдельный proxy повторяет архитектуру референса и отделяет ключ от статической сборки. Prometheus 9090 и Grafana 3000 доступны отдельно по HTTP только на loopback, как в ExactMatch; публикации через proxy в этом изменении нет. Порты мониторинга переопределяются окружением для параллельных test projects.

### 2. Сертификат и ключ

Entrypoint proxy генерирует RSA 3072/SHA-256 self-signed сертификат на 365 дней через OpenSSL: SAN DNS localhost, IP 127.0.0.1 и ::1; TLS 1.2/1.3. Project-scoped `proxy_certs` сохраняет пару между restart/recreate. Фиксированных container_name и глобальных имён volumes нет. Ключ создаётся с umask 077, не попадает в image/repo/logs. При частичной паре, несовпадении ключа, невалидном или просроченном сертификате — явная ошибка без перезаписи; при полной валидной паре повторной генерации нет. README описывает ручное сохранение и замену пары, без автоматического удаления volume. В браузере ожидается предупреждение доверия; smoke доверяет конкретному сертификату выбранного project и проверяет hostname, срок и SAN, не использует глобальное отключение TLS verification.

### 3. HTTP-метрики

Каждый API имеет собственный registry prometheus-client и ASGI middleware. Планируется одна новая runtime Python-зависимость в каждом сервисе; общий Python workspace не вводится. Контракт: `http_requests_total{method,route,status}` и `http_request_duration_seconds{method,route}` histogram с границами 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10 секунд. Route — шаблон FastAPI, неизвестный путь — `unmatched`; неизвестный method — `OTHER` (известные GET/POST/PUT/PATCH/DELETE/HEAD/OPTIONS). Без path/query/body/идентификаторов клиентов, паролей и заголовков. Исключить `/metrics` и оба `/health/*`. Необработанная ошибка учитывается как 500 и сохраняет исходное поведение ответа. Измерение заканчивается после отправки последнего фрагмента ответа.

`GET /metrics` возвращает Prometheus text format и не вызывает БД/Redis. В production доступен Prometheus по внутренней сети напрямую, внешние `/metrics`, `/api/identity/metrics`, `/api/salon/metrics` (включая варианты с завершающим slash и query) возвращают 404 на proxy. Host API в dev доступны только на loopback. Один API-процесс на контейнер; multiprocess registry не добавляется. `up` показывает успешный scrape, а не готовность БД — на дашборде и в правиле это явно обозначено.

Альтернативы: писать формат и histogram вручную увеличивает объём собственного кода; instrumentator вводит дополнительную зависимость и менее явный контракт labels. Выбран минимальный prometheus-client, точная версия — после проверки совместимости и согласования.

### 4. Сбор и Grafana

Prometheus опрашивает `identity:8000/metrics` и `salon:8000/metrics` каждые 15 секунд с timeout 5 секунд, jobs `identity`/`salon`; хранение 15 дней в project-scoped `prometheus_data`. Grafana использует `grafana_data`, обязательный `GRAFANA_ADMIN_PASSWORD` из env, регистрацию и anonymous access отключить. Повторный запуск с существующей БД Grafana не обещает сменить admin password через env; процедура смены документируется отдельно.

Provisioning read-only: источник UID `prometheus`, dashboard UID `sunrise-api`, panels по каждому job: scrape up, requests/s, доля 5xx, p95. Пустая выборка/нулевой трафик не создаёт Infinity/NaN; latency может показывать No data до первого запроса. Alert rule отдельно для каждого job: scrape failure на протяжении 30 секунд, evaluation 20 секунд, NoData/Error тоже Alerting, без внешнего contact point. API и worker не зависят от Prometheus/Grafana и не посылают им данные. Мониторинг не получает credentials БД и доступ к Docker socket/host mounts/privileged.

### 5. Версии и согласование

Python/Node/Nginx/БД и текущие lock versions сохраняются. До изменения manifests необходимо предъявить точные совместимые версии prometheus-client, Prometheus и Grafana, полные image digests и точную версию OpenSSL из выбранного базового образа/репозитория, проверить доступность по первичным источникам и согласовать новые зависимости. Ниже зафиксированы проверенные и явно согласованные пользователем версии и digests; критерий согласования перед установкой выполнен. Автообновления и latest запрещены. OpenSSL — build/runtime package proxy, не host prerequisite.

### Согласованные версии после проверки 2026-10-20

| Компонент | Предлагаемая фиксация | Основание |
|---|---|---|
| Python client обоих API | `prometheus-client==0.22.1` | Та же версия, что ExactMatch; PyPI подтверждает Python >=3.9, classifier Python 3.13, отсутствие обязательных дополнительных зависимостей |
| Prometheus | `prom/prometheus:v3.5.0@sha256:63805ebb8d2b3920190daf1cb14a60871b16fd38bed42b857a3182bc621f4996` | Версия ExactMatch; digest сверён с Docker registry через imagetools |
| Grafana | `grafana/grafana:12.1.1@sha256:a1701c2180249361737a99a01bc770db39381640e4d631825d38ff4535efa47d` | Версия ExactMatch; digest сверён с Docker registry через imagetools |
| TLS toolkit proxy | `openssl=3.5.9-r0` для Alpine 3.24 x86_64 | Текущий frontend image сообщает Alpine 3.24.2/Nginx 1.30.5; официальный APKINDEX содержит openssl и libssl3/libcrypto3 этой версии |

Источники: https://pypi.org/pypi/prometheus-client/0.22.1/json ; https://github.com/prometheus/prometheus/releases/tag/v3.5.0 ; https://github.com/grafana/grafana/releases/tag/v12.1.1 ; https://dl-cdn.alpinelinux.org/alpine/v3.24/main/x86_64/APKINDEX.tar.gz . Существующий Nginx tag/digest сохраняется. Это подбор по референсу, не утверждение об актуальности последних релизов. Установка, runtime-совместимость и полный build ещё не проверены. Пользователь явно согласовал все четыре версии перед реализацией. Runtime-совместимость проверяется задачами реализации.

## Risks / Trade-offs

- Самоподписанный сертификат не доверен браузером → документировать доверие конкретному сертификату и запрет переносить его как публично доверенный.
- Ключ в volume требует сохранности и проверки срока → строгие права, fail при повреждении/истечении, ручная документированная ротация.
- Monitoring HTTP на loopback предназначен для локальной топологии → реальное удалённое развёртывание потребует отдельного решения доступа.
- Registry обнуляется после restart API → панели используют rate, persistence относится к Prometheus/Grafana, не counters процесса.
- Два proxy добавляют переход → сохранить измеренные readiness budgets и проверить recreate каждого upstream.

## Migration Plan

Схемы и Alembic heads не меняются. После согласования зависимостей и RED/GREEN собрать весь стек в новом подтверждённом `sunrise-test-*` project с отдельными портами, не затрагивая существующие пользовательские изменения. Проверить compose config, health/migrations, trusted HTTPS, redirects, маршруты, targets и provisioning. Изменяющие состояние/fault-сценарии — только после проверки labels/volumes/портов; восстановить процессы в finally, ничего не удалять.

Проверить restart/recreate на тех же volumes: fingerprint сертификата, история Prometheus, объект Grafana сохраняются. Для restore обеих БД применить существующую процедуру с обновлёнными портами; новые volumes мониторинга/ключа описать отдельно от pg_dump. Откат — остановить новый стек с сохранением volumes и вернуть прежнюю Compose-конфигурацию, без downgrade БД.

Ревью: требования → тесты и фактический RED/GREEN → код → diff и границы MVP. Финальная приёмка: `./scripts/check.sh`, dev startup/migrations/`smoke-local`, полный production build/up и `smoke-prod`, отказ одного API и восстановление alert, отказ мониторинга без потери API/worker, DNS recreate и persistence. Production smoke сохраняет общий deadline 120 секунд; длительные alert/fault-сценарии выполняются отдельно. Playwright не запускается. Таблица команд/PASS/FAIL/NOT RUN обязательна; непроверенные критерии оставляют задачи открытыми.

## Согласованная корректировка интервала

Grafana 12.1.1 требует кратность scheduler interval=10s. Пользователь явно
согласовал замену evaluation=15s на 20s. Порог for=30s и контракт перехода
за 90s сохранены. Интервал scrape Prometheus остаётся 15s.
