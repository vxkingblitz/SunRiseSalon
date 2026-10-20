# Assertions production-приёмки

Изменения состояния допустимы только при `BOOTSTRAP_TEST_ENV=1` в новом project `sunrise-test-*`; перед действиями проверять labels контейнеров и volume. Отсутствие runtime/образа не считается RED маршрутизации.

1. На минимальном runnable Docker CLI стенде запустить `scripts/probe_http.py` через stdin Python в salon: HTML/assets, SPA fallback, API live/ready/JSON 404/OpenAPI. Стандартный Nginx должен дать RED отсутствующих routes, после Nginx config — GREEN.
2. Проверить сборку с секрет-маркерами в .env, backups, host .venv/node_modules; маркеры и host файлы отсутствуют во всех слоях, pytest/httpx отсутствуют в runtime.
3. В полном Compose проверить labels, healthy сервисы, migration exits=0 и только loopback proxy HTTP/HTTPS и Prometheus/Grafana ports. API зависят от своей migration job, worker от salon-migrate и Redis; между migration jobs зависимости нет.
4. В отдельном test project принудительно завершить identity-migrate ошибкой: identity не стартует, salon и worker доступны; восстановить в finally. Проверить также отказ salon-migrate.
5. Остановить production PostgreSQL при одновременно работающем dev: smoke-prod должен вернуть ненулевой код; live остаётся доступен, ready 503. Восстановить в finally.
6. Пересоздать API, заняв старый адрес временным контейнером: новый IP должен отличаться. Без рестарта Nginx proxy восстанавливается ≤30 с после готовности API; второй API остаётся доступен. Временный контейнер остановить, volume не удалять.
7. Повторить smoke-prod после восстановления. Измерить время <120 с. Runtime probes используют stdlib/Psycopg/Celery, не uv/pytest/httpx/host Python или Node.


## HTTPS и мониторинг

Текущая приёмка дополнительно требует trusted HTTPS (сертификат выбранного
project, hostname/SAN/срок), HTTP 308 с настроенным HTTPS-портом, сохранность
fingerprint, запрет внешних `/metrics` и перезапись forwarded headers.
Проверить оба Prometheus targets, provisioning Grafana и конечные значения
requests/s, 5xx fraction и p95 на синтетическом трафике; при отсутствии запросов
частота/доля ошибок равны нулю, p95 — No data.

В подтверждённом новом test project остановить один API: соответствующий alert
становится firing ≤90s, другой остаётся Normal; после восстановления alert
становится Normal ≤90s. Evaluation=20s, for=30s. При остановке мониторинга API и
worker остаются доступны. Recreate Prometheus/Grafana/proxy с теми же volumes
сохраняет исторический sample, синтетический объект Grafana и fingerprint.
Смена IP API и frontend не требует рестарта proxy: маршрутизация восстанавливается
≤30s после healthy. Восстановить процессы в finally, volumes не удалять.

Фактические результаты и команды: [monitoring-validation.md](monitoring-validation.md).
