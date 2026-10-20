# Proposal

## Why

Сейчас production-каркас доступен по HTTP через frontend/Nginx, а состояние API видно только через live/ready. Нужны HTTPS с самоподписанным сертификатом и наблюдение за HTTP обоих сервисов по образцу соседнего ExactMatch, чтобы проверять доступность, ошибки и задержки до появления CRM.

## What Changes

- Добавить отдельный Nginx reverse proxy перед существующим frontend/Nginx, HTTP → HTTPS и создание сертификата localhost при первом запуске с сохранением в project-scoped volume.
- Добавить внутренний `/metrics` в identity и salon, Prometheus и Grafana с постоянными данными, provisioning источника, дашборда и правила недоступности API.
- Согласованная граница: без экспортёров, cAdvisor, метрик БД/контейнеров и worker. Без новых доменных функций, внешних уведомлений, Alertmanager, ACME и реального production deployment.
- **BREAKING**: production HTTP на 8080 перенаправляет на HTTPS (предлагаемый порт 8443); frontend больше не публикует host-порт. Prometheus/Grafana публикуются только на loopback 9090/3000, как в ExactMatch.
- Обновить smoke, документацию запуска, восстановления и архитектурный контекст после реализации. Обычный dev-сценарий с host-процессами сохранить.

## Capabilities

### New Capabilities

- `api-observability`: внутренние HTTP-метрики двух API, сбор Prometheus, provisioning Grafana и независимость приложения от мониторинга.
- `local-tls`: отдельный reverse proxy, жизненный цикл самоподписанного сертификата и HTTPS.

### Modified Capabilities

- `project-launch`: состав production Compose, порты и сохранение маршрутизации через новый proxy.
- `project-quality`: приёмка TLS, метрик, provisioning и сохранности данных выбранного стека.

## Impact

Будущие изменения: `compose.prod.yaml`, новые `infra/proxy/`, `infra/prometheus/`, `infra/grafana/`, оба `app/main.py`, модули метрик и tests, manifests/locks сервисов, `.env.example`, `scripts/smoke-prod.sh`, runtime probes и их тесты, README, AGENTS.md, `openspec/config.yaml` и отчёт приёмки. Изменений схем БД и миграций не требуется.

Основание: прочитаны docker-compose.yml, nginx/*, prometheus/prometheus.yml и provisioning/dashboard ExactMatch. Их фиксированные container/volume names, старые версии Nginx и доступ экспортёров к хосту/БД не переносятся. Новые версии Prometheus/Grafana, prometheus-client и OpenSSL требуют отдельной фиксации и согласования до установки; версии текущего стека не меняются. Порты 8443/9090/3000 и retention 15 дней — предлагаемые настройки, не наблюдаемое текущее поведение.
