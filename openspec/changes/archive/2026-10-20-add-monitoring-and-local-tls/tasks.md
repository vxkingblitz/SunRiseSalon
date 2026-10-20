# Tasks

## 1. Фиксация новых зависимостей

- [x] 1.1 Проверить по первичным источникам доступные совместимые версии prometheus-client, Prometheus, Grafana и OpenSSL для proxy на согласованном Nginx; предъявить пользователю точные версии и image digests и получить согласование до установки. Критерий: решения записаны в design, существующие версии не заменены (`project-launch`: воспроизводимость).
- [x] 1.2 После 1.1 добавить только согласованный prometheus-client в отдельные manifests/locks обоих API; критерий: `uv sync --locked` каждого сервиса проходит, повторный sync не меняет locks, согласованные существующие прямые версии сохранены.

## 2. Метрики API

- [x] 2.1 Написать pytest-контракты каждого сервиса до кода: exposition, counter/histogram, шаблон route/unmatched/OTHER, 500 без изменения ответа, отсутствие secrets, исключение health/scrape и независимость от БД/Redis; критерий: ожидаемый RED по отсутствующему поведению (`api-observability`: внутренние метрики, ограниченные labels).
- [x] 2.2 Реализовать отдельный registry и инструментирование каждого API; критерий: тесты 2.1 GREEN, pytest/Ruff check/format/mypy обоих сервисов проходят без инфраструктуры, health deadlines не ухудшены.
- [x] 2.3 Документировать внутренний `/metrics`, значения labels, buckets, сброс counters при restart и различие up/ready в README; критерий: примеры exposition соответствуют фактическому ответу, доменных API/миграций не появилось.

## 3. TLS proxy

- [x] 3.1 До реализации написать проверки redirect/port/path/query, TLS/SAN, сохранения fingerprint, неполной/повреждённой/несовпадающей/просроченной пары, spoofed headers и внешних metrics 404. Критерий: assertions готовы до инфраструктуры; RED сетевого поведения фиксируется только на runnable healthy test stack (`local-tls`, `api-observability`: внешний scrape).
- [x] 3.2 Реализовать отдельный proxy image/config/entrypoint и project-scoped cert volume, изменить production frontend на внутренний сервис; критерий: build, nginx config test и проверки 3.1 GREEN на новом проверенном test project, при невалидной паре файлы не перезаписываются, secrets не найдены в слоях/логах.
- [x] 3.3 Обновить `.env.example`, README и AGENTS.md командами HTTP/HTTPS, port overrides, доверия сертификату и ручной ротации/сохранения ключа; критерий: команды первого и повторного запуска выполнены, fingerprint сохранён, существующие volumes не удалены.

## 4. Prometheus и Grafana

- [x] 4.1 До конфигурации написать assertions состава/loopback-портов, health, двух targets, persistence и Grafana provisioning/auth/alert; критерий: RED ожидаемых контрактов зафиксирован на runnable test stack, отсутствие образов/сети обозначено NOT RUN (`api-observability`, `project-launch`).
- [x] 4.2 Добавить закреплённые images, healthchecks, конфигурацию сбора/retention, volumes и provisioning источника/дашборда/двух alert rules без внешнего contact point; критерий: проверки 4.1 GREEN, promtool config check проходит, два targets up=1, панели показывают синтетический трафик, нет exporter/cAdvisor/privileged/host mounts/DB credentials.
- [x] 4.3 Документировать env/порты мониторинга, admin password и его смену для существующего Grafana volume, scope данных и сохранение новых volumes в README/AGENTS.md и актуализировать `openspec/config.yaml`; критерий: инструкции проверены на первом и повторном запуске, pg_dump не объявлен backup мониторинга/сертификата.

## 5. Smoke и сквозная приёмка

- [x] 5.1 До правки smoke расширить тесты target/port guards и runtime probes для нового состава, trusted TLS без insecure mode, redirect и provisioning; критерий: RED конкретных контрактов, неверный project/сертификат отклоняется (`project-quality`: проверки реального запуска).
- [x] 5.2 Обновить smoke-prod и probes: критерий GREEN 5.1 и реальный smoke ≤120 секунд с Bash/Docker CLI на хосте, без host Python/Node/dev dependencies/auto-install; dev smoke остаётся работоспособным.
- [x] 5.3 На подтверждённом новом `sunrise-test-*` выполнить отказ одного API и alert/recovery ≤90 секунд на переход, отказ мониторинга без потери API/worker, restart/recreate с persistence и новые IP API/frontend с восстановлением proxy ≤30 секунд; критерий: фактические измерения и восстановление в finally, fingerprint/история Prometheus/синтетический объект Grafana сохранены, соседний стек не затронут.
- [x] 5.4 Выполнить `./scripts/check.sh` (pytest, Ruff check/format, mypy, ESLint, Vitest, build), dev startup с миграциями и smoke-local, production config/build/up --wait и smoke-prod на стандартных/переопределённых портах, обновлённый restore БД; критерий: применимые проверки PASS, таблица «команда | рабочий каталог | PASS/FAIL/NOT RUN | причина и влияние» записана в docs; Playwright не запущен, недоступные проверки оставляют критерии открытыми.
- [x] 5.5 Провести ревью требований → RED/GREEN → кода → diff, проверить согласованность артефактов и `openspec validate add-monitoring-and-local-tls --strict`; критерий: нет расширения CRM, изменений чужих пользовательских правок, новых ролей/задач/Beat, неутверждённых зависимостей и ложных отметок завершения.

## Workflow follow-up

- После завершённой приёмки синхронизировать delta specs с main specs и архивировать изменение соответствующими OpenSpec навыками.
