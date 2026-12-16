## MODIFIED Requirements

### Requirement: Полный production Compose
После подготовки `.env` команда `docker compose -f compose.prod.yaml up -d --build` SHALL собирать и запускать identity, salon, frontend/Nginx, отдельный TLS proxy/Nginx, PostgreSQL, Redis, отдельный Celery worker, Prometheus и Grafana без Python/Node на хосте. Сервисы миграций SHALL завершаться успешно до запуска соответствующего API и worker. Proxy SHALL публиковать только loopback HTTP 8080 и HTTPS 8443, Prometheus и Grafana — только loopback 9090 и 3000; порты SHALL переопределяться окружением. Frontend, БД, Redis и API MUST NOT публиковать порты хоста. Identity SHALL иметь отдельный постоянный project-scoped volume экспорта, не смонтированный в других сервисах. Парольная фраза SHALL вводиться через UI после каждого запуска, а не передаваться в env. Готовность SHALL проверяться у инфраструктуры, двух API, обоих Nginx, worker, Prometheus и Grafana. Мониторинг MUST NOT блокировать запуск API и worker.

#### Scenario: Подъём всего стека
- **WHEN** в локальном изолированном окружении выполнена production-команда с валидным `.env`
- **THEN** миграции завершены с кодом 0, до ввода фразы identity жив, но не готов; UI и экран разблокировки доступны; после ввода правильной фразы все длительно работающие сервисы здоровы, frontend и оба API доступны через HTTPS proxy на 8443, HTTP 8080 перенаправляет на HTTPS, Prometheus и Grafana доступны на loopback, а Vite dev server и Beat отсутствуют

#### Scenario: Миграция завершилась ошибкой
- **WHEN** миграция identity или salon завершилась ненулевым кодом
- **THEN** соответствующий API, а для salon также worker, не стартуют, и ошибка видна в состоянии Compose

#### Scenario: Независимость миграционных цепочек
- **WHEN** в новом тестовом project identity-migrate завершается ошибкой при доступной БД salon и успешной salon-migrate
- **THEN** identity не стартует, но salon и worker могут быть запущены и проходят собственные проверки; salon-migrate не зависит от identity-migrate

#### Scenario: Доступность UI до разблокировки
- **WHEN** Compose запускается с закрытым accounts.enc
- **THEN** frontend и proxy стартуют без зависимости от healthy identity; начальный up выполняется без --wait, после разблокировки up -d --wait и smoke подтверждают готовность; --wait до ввода фразы не считается успешной приёмкой
