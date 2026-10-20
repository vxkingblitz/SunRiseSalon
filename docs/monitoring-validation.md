# Приёмка add-monitoring-and-local-tls

Проверено 2026-10-20. Реализованы внутренние HTTP-метрики identity/salon,
Prometheus, Grafana с provisioning и отдельный TLS reverse proxy. Экспортёры,
cAdvisor, бизнес-функции, Celery tasks/Beat и внешние уведомления не добавлены.
Все обязательные критерии изменения подтверждены.

Пользователь согласовал prometheus-client 0.22.1, Prometheus 3.5.0, Grafana 12.1.1,
OpenSSL 3.5.9-r0 и отдельно замену evaluation=15s на 20s (scheduler Grafana требует
кратность 10s). Scrape=15s, timeout=5s, alert for=30s, предел перехода=90s.
Версии исходного стека сохранены; lock diff добавляет только prometheus-client.
Полные image digests записаны в Compose/Dockerfile и design изменения.

## Результаты

Все команды выполнялись из корня, кроме явно указанных каталогов.
В Compose-командах ниже `C` означает:
`docker compose --env-file /tmp/sunrise-monitoring.env -p sunrise-test-monitoring-20261020 -f compose.prod.yaml`.
Тестовый env содержит только синтетические credentials и порты 18080/18443/19090/13000.
Для restore project `sunrise-test-monitoring-restore-20261020` использованы стандартные
порты 8080/8443/9090/3000; source и restore работали одновременно.

| Команда / сценарий | Рабочий каталог | PASS/FAIL/NOT RUN | Причина и влияние |
|---|---|---|---|
| `uv sync --locked` | Каждый backend-сервис | PASS | Повторная установка из lock проходит, существующие версии сохранены |
| `uv run pytest tests/test_metrics.py -q` до реализации | Каждый backend-сервис | PASS | Ожидаемый RED: по 2 падения — `/metrics` 404 и отсутствующий модуль |
| `uv run pytest` | identity / salon | PASS | 22 / 46 тестов, включая metrics и guard regression |
| `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app` | Каждый backend-сервис | PASS | Без ошибок |
| `npm ci` | frontend | PASS | Зафиксированные 216 пакетов, lock не менялся |
| `./scripts/check.sh` | Корень | PASS | Все 11 checks: 73 ordinary tests, Ruff/format/mypy, ESLint/Vitest/build; без Playwright |
| Проверка healthy исходного test stack до новой конфигурации | Корень | PASS | Ожидаемый RED: HTTP=200 вместо 308; Prometheus/Grafana отсутствовали при готовом исходном runtime |
| `C config --quiet`, `C up -d --build --wait` | Корень | PASS | Полный стек собран/запущен, миграции exited/0, все длительные сервисы healthy после исправления evaluation |
| `docker run --rm --network none --entrypoint sh -v "$PWD/scripts/test_tls_pairs.sh:/test_tls_pairs.sh:ro" sunrise-proxy:monitoring /test_tls_pairs.sh` | Корень | PASS | Генерация/reuse, SAN, key=600; incomplete/corrupt/mismatch/expired отклонены без замены файлов |
| `C exec -T proxy nginx -t` | Корень | PASS | Конфигурация proxy корректна |
| `C exec -T prometheus promtool check config /etc/prometheus/prometheus.yml` | Корень | PASS | Два API jobs, scrape/timeout соответствуют контракту |
| `scripts/probe_tls.py` через stdlib salon с сертификатом выбранного project | Корень | PASS | Проверенные TLS hostname/trust/срок, redirect/port/path/query, assets/SPA/API, external metrics 404; TLS 1.1 отдельно отклонён |
| `python3 /tmp/sunrise-forwarded.py` | Корень | PASS | Отдельная test network/синтетический HTTP server подтвердили перезапись forwarded headers; процессы остановлены в finally |
| `C up -d --no-deps --force-recreate --wait proxy` | Корень | PASS | Fingerprint сохранился, host HTTPS прошёл trusted проверку |
| `python3 /tmp/sunrise-monitoring-basic.py` | Корень | PASS | Два targets, provisioning, auth, eval=20s/for=30s/NoData/Error; все панели возвращают оба job и конечные значения на синтетическом трафике |
| `python3 /tmp/sunrise-monitoring-faults.py` | Корень | PASS | Identity alert firing за 64.249s, recovery за 14.065s, salon Normal; monitoring outage не нарушает API/worker; recreate сохранил historical sample, объект Grafana и сертификат |
| `python3 /tmp/sunrise-monitoring-dns.py` | Корень | PASS | Identity IP 172.20.0.6 → 172.20.0.11, frontend 172.20.0.9 → 172.20.0.6; HTTPS восстановлен за 1.044s / 0.939s после healthy без рестарта proxy |
| `COMPOSE_ENV_FILES=/tmp/sunrise-monitoring.env PATH=/tmp/sunrise-monitoring-docker-only ./scripts/smoke-prod.sh --project sunrise-test-monitoring-20261020` | Корень | PASS | Финальный smoke за 7s, только Bash/Docker на хосте, без Python/Node/dev dependencies/auto-install |
| Полный restore stack `up -d --wait --no-build` и `smoke-prod.sh --project sunrise-test-monitoring-restore-20261020` | Корень | PASS | Новые volumes мониторинга/сертификата, стандартные порты, smoke за 7s с тем же ограниченным PATH |
| `python3 /tmp/sunrise-check-dev.py` | Корень | PASS | Host API/Vite/worker, явные миграции, smoke-local; процессы/infra остановлены в finally |
| `UV_NO_SYNC=1 uv run --project backend/services/salon pytest backend/tests` с opt-in/явными test DSN | Корень | PASS | 14 integration tests, guard/изоляция/привилегии/повторные миграции в sunrise-test-monitoring-dev-20261020 |
| `python3 /tmp/sunrise-restore-monitoring.py` | Корень | PASS | pg_dump/pg_restore обеих test БД в новый restore project; контрольные данные/heads совпали, источник сохранён |
| `docker image save -o /tmp/sunrise-monitoring-images-final.tar ...` и `python3 scripts/check_image_layers.py /tmp/sunrise-monitoring-images-final.tar` | Корень | PASS | 27 финальных слоёв без bootstrap sentinel; дополнительный scan не нашёл private PEM keys |
| `uv run --project backend/services/salon pytest backend/services/salon/tests/test_smoke_guards.py -q -k unterminated` до/после исправления | Корень | PASS | Ожидаемый RED терял последнюю строку Docker без newline; GREEN сохраняет base64 сертификата/credentials |
| `openspec validate add-monitoring-and-local-tls --strict` | Корень | PASS | Финальные planning/delta artifacts согласованы, eval=20s |
| `openspec validate --specs` | Корень | PASS | Все 7 main specs; предупреждения длины сохранённых requirement blocks, без потери существующих сценариев |
| `git diff --check` | Корень | FAIL | Только 8 trailing-whitespace строк compose.prod.yaml, существовавших до задачи; пользовательское форматирование сохранено, на runtime не влияет |
| Playwright | — | NOT RUN | Не запрошен, обычные команды не запускают |
| Реальное production deployment | — | NOT RUN | Вне задачи; полный production Compose проверен локально |

Вспомогательные orchestrators в `/tmp` были разовыми инструментами приёмки;
они проверяли project/volume labels и использовали synthetic env без вывода credentials.
В репозитории остаются постоянные smoke/probes, certificate lifecycle test и pytest
регрессии; сценарии отказов описаны в production-acceptance.md. `/tmp` может очищаться
системой. Тестовые env/dumps не добавлены в Git. Docker volumes/данные не удалялись.
В тестовых БД оставлены synthetic monitoring_acceptance_marker; в Grafana — отдельный
synthetic dashboard для доказательства persistence. Тестовые процессы восстановлены
после отказов и остановлены после приёмки с сохранением volumes.

## Найденные и исправленные ошибки

- Grafana отклонила 15s evaluation: пользователь согласовал 20s, повторный запуск healthy.
- Старый smoke ожидал host-port frontend: RED, затем проверяет proxy и loopback мониторинга.
- Docker helper терял вывод без завершающего newline: regression RED/GREEN, TLS smoke проходит.
- PromQL доли 5xx терял строки при отсутствии ошибок из-за несовпадения labels fallback:
  RED на реальном трафике, исправлена агрегация fallback по job, GREEN. p95 фильтрует
  NaN при нулевом трафике в No data.
- После restart API первые 20s трафика не гарантировали два sample для rate. Разовая
  фикстура даёт 35s при scrape=15s; требования положительного rate/двух job сохранены.
- Первые sandbox/network попытки TestClient/npm/uv не были runnable проверками:
  повторены вне sandbox. Первые dev/check запуски без готового node_modules не прошли;
  после установки повторные запуски PASS. Это не засчитывалось как RED контракта.
- Фикстура expired cert использует абсолютные даты 2020 года: OpenSSL отклоняет -days -1.
  Требование отказа просроченной пары не ослаблялось.

Ревью выполнено в порядке требования → RED/GREEN → код → diff/MVP. API остаются
техническими; OpenAPI без доменных endpoints, БД/роли/миграционные цепочки сохранены.
Пользовательские удаление LICENSE, правки форматирования Dockerfile/Compose и
`plans/` не изменены. Оставшихся обязательных неподтверждённых критериев нет.

Завершение OpenSpec: все 16 задач закрыты; main specs синхронизированы и
повторно проверены (7 PASS). Изменение архивировано в
`openspec/changes/archive/2026-10-20-add-monitoring-and-local-tls/` с сохранением
`.openspec.yaml`; `openspec list --json` не содержит активных изменений.
