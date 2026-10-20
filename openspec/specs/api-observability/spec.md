# api-observability Specification

## Purpose

Определяет сбор технических HTTP-метрик двух API и их просмотр в Grafana без доступа мониторинга к бизнес-данным, БД и ресурсам хоста.

## Requirements

### Requirement: Внутренние метрики HTTP
Каждый API SHALL отдавать GET `/metrics` с HTTP 200 и Prometheus text format независимо от БД/Redis. Метрики SHALL включать `http_requests_total{method,route,status}` и histogram `http_request_duration_seconds{method,route}`. Health и scrape endpoints MUST NOT учитываться; ошибки 500 SHALL учитываться без изменения ответа приложения.

#### Scenario: Запрос и ошибка
- **WHEN** выполнены синтетические успешный запрос и запрос с управляемой ошибкой 500, затем GET `/metrics`
- **THEN** counters возрастают по соответствующим status, histogram содержит наблюдения, исходные ответы сохранены; дополнительные health/scrape не меняют HTTP-метрики

#### Scenario: Недоступна инфраструктура
- **WHEN** БД и Redis недоступны
- **THEN** `/metrics` возвращает 200, live остаётся 200, ready отражает состояние собственной БД

### Requirement: Ограниченные labels и доступ
Метрики MUST NOT включать секреты, персональные данные, raw URL/query или произвольные идентификаторы. Route SHALL быть шаблоном маршрута или `unmatched`, method — известным HTTP-методом или `OTHER`. Production proxy MUST NOT публиковать endpoints метрик.

#### Scenario: Произвольные пути
- **WHEN** отправлены запросы с разными неизвестными путями, query с синтетическим секретом и нестандартными methods
- **THEN** labels используют `unmatched`/`OTHER`, число комбинаций не растёт с числом путей, маркеры секретов отсутствуют в exposition

#### Scenario: Внешний scrape запрещён
- **WHEN** через HTTPS запрошены `/metrics`, `/api/identity/metrics`, `/api/salon/metrics`, включая trailing slash и query
- **THEN** возвращается 404, а внутренний scrape Prometheus обоих API успешен

### Requirement: Сбор Prometheus
Prometheus SHALL собирать оба API каждые 15 секунд, timeout 5 секунд, jobs `identity`/`salon`, и сохранять данные 15 дней в project-scoped volume. Экспортёры, cAdvisor, host privileges и DB credentials MUST NOT добавляться.

#### Scenario: Два targets
- **WHEN** полный production-стек готов и прошли два scrape intervals
- **THEN** оба target имеют up=1, запросы PromQL возвращают HTTP-метрики каждого job, compose не содержит экспортёров, privileged или host mounts мониторинга

### Requirement: Подготовленная Grafana
Grafana SHALL иметь постоянные данные, обязательный admin password из env, отключённые signup/anonymous access, provisioning источника `prometheus`, дашборда `sunrise-api` с up, requests/s, 5xx fraction и p95 по обоим API. Правило scrape-недоступности SHALL переходить в Alerting после 30 секунд отказа с evaluation 20 секунд; NoData/Error SHALL считаться Alerting. Внешние уведомления MUST NOT добавляться.

#### Scenario: Первый запуск без ручной настройки
- **WHEN** Grafana запускается на новом volume с валидным env
- **THEN** источник, дашборд и правила присутствуют через API provisioning, anonymous dashboard access запрещён, панели не содержат Infinity/NaN при нулевом трафике

#### Scenario: Отказ одного API
- **WHEN** один API остановлен в подтверждённом тестовом project, затем восстановлен
- **THEN** в пределах 90 секунд соответствующее правило становится Alerting, второе остаётся Normal, после восстановления за 90 секунд правило возвращается в Normal; это состояние обозначает scrape, не готовность БД

### Requirement: Независимость и сохранность мониторинга
API и worker MUST NOT зависеть от доступности Prometheus/Grafana. Данные Prometheus и Grafana SHALL сохраняться после restart/recreate на тех же project-scoped volumes.

#### Scenario: Мониторинг остановлен
- **WHEN** Prometheus и Grafana остановлены в тестовом project
- **THEN** оба API live/ready и адресованный worker ping проходят; после восстановления ранее записанная серия Prometheus и сохранённый объект Grafana доступны
