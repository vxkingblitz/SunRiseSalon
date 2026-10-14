# Assertions production-приёмки

Изменения состояния допустимы только при `BOOTSTRAP_TEST_ENV=1` в новом project `sunrise-test-*`; перед действиями проверять labels контейнеров и volume. Отсутствие runtime/образа не считается RED маршрутизации.

1. На минимальном runnable Docker CLI стенде запустить `scripts/probe_http.py` через stdin Python в salon: HTML/assets, SPA fallback, API live/ready/JSON 404/OpenAPI. Стандартный Nginx должен дать RED отсутствующих routes, после Nginx config — GREEN.
2. Проверить сборку с секрет-маркерами в .env, backups, host .venv/node_modules; маркеры и host файлы отсутствуют во всех слоях, pytest/httpx отсутствуют в runtime.
3. В полном Compose проверить labels, healthy сервисы, migration exits=0 и только loopback frontend port. API зависят от своей migration job, worker от salon-migrate и Redis; между migration jobs зависимости нет.
4. В отдельном test project принудительно завершить identity-migrate ошибкой: identity не стартует, salon и worker доступны; восстановить в finally. Проверить также отказ salon-migrate.
5. Остановить production PostgreSQL при одновременно работающем dev: smoke-prod должен вернуть ненулевой код; live остаётся доступен, ready 503. Восстановить в finally.
6. Пересоздать API, заняв старый адрес временным контейнером: новый IP должен отличаться. Без рестарта Nginx proxy восстанавливается ≤30 с после готовности API; второй API остаётся доступен. Временный контейнер остановить, volume не удалять.
7. Повторить smoke-prod после восстановления. Измерить время <120 с. Runtime probes используют stdlib/Psycopg/Celery, не uv/pytest/httpx/host Python или Node.
