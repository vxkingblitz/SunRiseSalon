## MODIFIED Requirements

### Requirement: Проверки реального запуска
Проект SHALL предоставлять отдельные команды `./scripts/smoke-local.sh --project <name>` и `./scripts/smoke-prod.sh --project <name>` для проверки уже запущенных соответствующих окружений с ограниченным ожиданием готовности. Они SHALL явно проверять target по Compose labels, адресам/портам, текущей БД/пользователю и worker destination, MUST NOT угадывать окружение или принимать ответ соседнего стека за успех. Production smoke SHALL работать с Bash/Docker CLI на хосте и только stdlib/runtime-зависимостями внутри выбранных контейнеров, без host Python/Node, pytest/httpx и автоустановки. Приёмка SHALL включать фактический локальный и production-запуск, health через HTTP в dev и проверенный HTTPS в production, redirect HTTP → HTTPS, внутренние метрики обоих API, Prometheus targets и Grafana provisioning, статические assets и SPA fallback, изоляцию БД, повторные миграции и ping реального worker. Эти проверки MUST NOT выдавать подменённый или eager-режим за проверку инфраструктуры и MUST NOT удалять данные/volumes.

#### Scenario: Проверка запущенного локального окружения
- **WHEN** PostgreSQL, Redis, оба API, Vite и worker запущены по README, затем выполнен `./scripts/smoke-local.sh --project <dev-project>`
- **THEN** за не более 120 секунд подтверждаются live/ready, доступность страницы и модулей Vite, изоляция БД и `pong` адресованного worker; при недоступном компоненте команда завершается ненулевым кодом

#### Scenario: Проверка запущенного production-окружения
- **WHEN** изолированный production Compose запущен без dev-зависимостей и host Python/Node, затем выполнен `./scripts/smoke-prod.sh --project <prod-project>`
- **THEN** за не более 120 секунд подтверждаются health сервисов, HTML и assets через HTTPS, redirect с настроенным портом, SAN/срок сертификата с доверием сертификату выбранного project, SPA fallback и API 404, запрет внешних metrics, Prometheus targets up=1, Grafana provisioning, разрешённые loopback-порты и отсутствие публикации внутренних портов, завершённые миграции и `pong` worker; БД и volumes не удаляются

#### Scenario: Соседний стек не подменяет цель проверки
- **WHEN** dev и production запущены одновременно, но в production отказала БД, либо smoke получил отсутствующий/неверный project
- **THEN** production smoke возвращает ненулевой код и не подтверждает localhost PostgreSQL dev-стека; неверный target отклоняется до probes

#### Scenario: Отказы и сохранность новых компонентов
- **WHEN** отдельно от bounded smoke в подтверждённом новом test project выполнены restart/recreate proxy и мониторинга, отказ одного API, отказ мониторинга и recreate frontend/API с новым IP
- **THEN** fingerprint сертификата и данные мониторинга сохраняются, alert отражает scrape failure и восстановление за 90 секунд на переход, API/worker не зависят от мониторинга, HTTPS proxy восстанавливается за 30 секунд после готовности upstream; процессы восстановлены в finally, volumes не удалены

