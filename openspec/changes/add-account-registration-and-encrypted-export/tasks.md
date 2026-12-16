# Tasks

Выполнять последовательно: закрыть критерии текущей задачи до следующей. Тестовый RED означает нарушение проверяемого контракта на runnable стенде; отсутствующие зависимости/сеть/стенд — NOT RUN. До запуска изменяющих данные и fault tests нужен подтверждённый новый sunrise-test-* project с guards/labels/volume/портами; тестовые assertions пишутся до инфраструктуры. Все данные синтетические. Планирование не означает выполнение задач ниже.

## 1. Контракт и подготовка

- [x] 1.1 Согласованно обновить AGENTS.md и openspec/config.yaml по принятым UI-bootstrap ADMIN, пустым начальным паролям и роли manager; результат: старые противоречащие правила заменены, прочие доменные ограничения и запрет неявного Playwright сохранены, strict validate изменения проходит (project-guidance).
- [x] 1.2 Добавить только identity зависимость pycryptodome==3.23.0 и обновить uv.lock; критерий: uv sync --locked и импорт Crypto.Cipher.AES/Crypto.Hash.MD2 на Python 3.13.16 успешны, существующие версии не изменены. При несовместимости не подбирать замену без согласования (design §3).

## 2. Схема, парольная политика и bootstrap

- [x] 2.1 Написать unit/API и отдельные PostgreSQL assertions для staff-accounts: пустой bootstrap, idempotence, единственный owner, casefold/NFKC uniqueness, Unicode-политика 8/32, повтор/регистр/пробельные; записать ожидаемые нарушения для RED, подготовить guards integration запуска. Критерий: тесты утверждают реальные контракты и не требуют изменения рабочего окружения.
- [x] 2.2 На healthy подтверждённом тестовом PostgreSQL выполнить RED из 2.1, затем добавить новую миграцию после identity_0001 и модели accounts/sessions/recovery_events/vault_state, hash/policy и bootstrap под advisory lock; критерий: GREEN, повторный upgrade head без изменений, единственный ADMIN с пустым hash, конкуренция не создаёт дублей, чужая БД не затронута (staff-accounts, account-vault «Хранение и владение»).
- [x] 2.3 Документировать реальные миграции, bootstrap и политику в README; выполнить pytest, Ruff check/format и mypy identity для этой группы. Критерий: проверки PASS, команды/результаты внесены в docs/account-access-validation.md, startup не исполняет Alembic.

## 3. Хранилище и публикация

- [x] 3.1 Написать и получить RED для известного MD2/AES вектора, scrypt verification, encrypt/decrypt, неправильной фразы/дополнения/формата/owner, полного снимка с лимитами, размера и отсутствия plaintext/temp утечек; реализовать crypto/serializer и получить GREEN (account-vault «Формат и криптография файла»). Критерий: не только roundtrip собственной реализации, пароли не MD2, соль пользовательских хешей различается.
- [ ] 3.2 Написать и получить RED для initialize/unlock/import/conflict/reconcile, трёх фраз и cooldown с restart; реализовать vault state machine и endpoints с временным pre-auth/CSRF контекстом. Критерий: GREEN, импорт только в пустую таблицу, reconcile сохраняет PostgreSQL, неверная фраза и отмена доступа не дают, фраза не сохраняется (account-vault).
- [ ] 3.3 Написать fault/concurrency assertions, получить RED только на healthy test стенде, реализовать mutex + SQL lock + ciphertext temp/fsync + commit/replace/fsync, shutdown и потерю advisory lock. Критерий: GREEN на сбоях до/после commit/replace, частичный файл не опубликован, старые снимки не затирают новые, ошибка после commit закрывает доступ, второй процесс не пишет (account-vault «Публикация изменений и остановка», «Хранение и владение»).
- [ ] 3.4 Добавить настройки пути и origin/cookie с безопасной валидацией, .gitignore/.dockerignore и README по .local/accounts.enc/явному reconcile/утрате фразы; критерий: config/secret tests и pytest/Ruff/format/mypy identity PASS, plaintext/фраза отсутствуют в логах/Git/образе; отчёт содержит RED/GREEN этой группы.

## 4. Вход, установка и сессии

- [ ] 4.1 Написать и получить RED для anonymous/setup/обычной сессии, пустого входа, несовпадения подтверждения, конкуренции setup, login неизвестного имени, 10 минут/8 часов и logout; реализовать auth endpoints, session hashing/cookie и CSRF после GREEN vault. Критерий: GREEN, setup разрешение не читает /auth/me или /staff, повторное использование невозможно (account-access).
- [ ] 4.2 Написать и получить RED для трёх ошибок и 15 минут, конкурентных запросов, ручной блокировки, перезапуска, отзыва сессий и сохранения ошибок в экспорте; реализовать проверку блокировок на каждом действии и публикацию счётчиков. Критерий: GREEN на границе срока, новые ошибки не продлевают срок, restart не снимает блокировку (account-access «Три ошибки входа», account-vault).
- [ ] 4.3 Написать и получить RED для смены своего пароля, неверного старого, флага ограничений, отзыва остальных сессий и отсутствия суточного лимита обычных смен; реализовать и получить GREEN. Критерий: старая сессия другого браузера отозвана, текущая не продлевает исходные 8 часов (account-access «Смена своего пароля»).
- [ ] 4.4 Проверить матрицу CSRF/Origin для pre-auth/setup/session, Secure/HttpOnly/SameSite/Path через proxy и отсутствие секретов в response/logs; обновить README по входу/выходу/сессиям. Критерий: pytest/Ruff/format/mypy PASS, secret marker tests PASS, в отчёте RED/GREEN и фактические команды (account-access «Защита cookie действий и секретов»).

## 5. Управление сотрудниками и восстановление

- [ ] 5.1 Написать и получить RED для GET/POST/PATCH staff с матрицей owner/manager/master/anonymous/setup и недопустимым owner/ADMIN; реализовать маршруты. Критерий: GREEN, менеджер не управляет сотрудниками, роль из клиента не даёт прав, unique conflict 409, изменение роли/ручная блокировка отзывает сессии, включение политики не ломает текущий пароль (staff-accounts).
- [ ] 5.2 Написать и получить RED для owner password-reset сотрудника, повторного подтверждения owner, owner recovery по фразе, отзыва setup/сессий и сохранения блокировок; реализовать и получить GREEN. Критерий: три ошибки подтверждения блокируют проверяемую запись, manager/master не сбрасывают других, фраза не становится паролем ADMIN (account-access «Восстановление сотрудника», «Восстановление владельца»).
- [ ] 5.3 Написать и получить RED для трёх успешных восстановлений за скользящие 24 часа, точной границы, retry_after и двух конкурентных сбросов при одном оставшемся; реализовать transactional events и получить GREEN. Критерий: четвёртый сброс 429 без изменения записи, первичная установка/обычная смена/отказ не расходуют лимит, экспорт/import/restart сохраняют историю (account-access «Лимиты восстановления»).
- [ ] 5.4 Обновить README матрицей управления и пошаговым восстановлением сотрудника/ADMIN, выполнить pytest/Ruff/format/mypy identity. Критерий: PASS, примеры с безопасными синтетическими данными, результаты этой группы внесены в отчёт (project-guidance).

## 6. Vue UI

- [ ] 6.1 Написать Vitest RED для маршрутов /unlock и /login, masked inputs/confirmation/отмены и CSRF получения; реализовать страницы и Pinia API context. Критерий: GREEN без browser mode, locked не разрешает вход, ошибки фразы/cooldown отображаются, секреты не остаются в storage (service-runtime, account-vault).
- [ ] 6.2 Написать Vitest RED для /password/setup, /password/change, /recover-owner и состояния истекшей/отозванной сессии; реализовать и получить GREEN. Критерий: совпадение паролей/политика/лимиты/отмена отображаются, ошибки не дают навигации к защищённым действиям (account-access).
- [ ] 6.3 Написать Vitest RED для /staff: owner table/create/role/block/policy/reset, запрет manager/master и safe fields; реализовать и получить GREEN. Критерий: все согласованные действия доступны через UI с обработкой 403/409/423/429/503, хеши нигде не отображаются (staff-accounts).
- [ ] 6.4 Написать Vitest RED для меню/guards, пустой /about, сохранения / со статусами двух сервисов; реализовать и получить GREEN, обновить README UI-маршрутами. Критерий: npm run lint, npm run test -- --run и npm run build PASS; Playwright не запускается (service-runtime).

## 7. Запуск и эксплуатация

- [ ] 7.1 Добавить assertions конфигурации и получить RED на отсутствии project-scoped accounts volume/неверной зависимости UI от healthy identity; изменить Compose/Dockerfile/.env.example. Критерий: GREEN, accounts volume только identity, фраза не в env/слоях, startup без --wait оставляет UI доступным при ready=503, после unlock достигается healthy (project-launch).
- [ ] 7.2 Проверить тестами RED/GREEN новую ready-семантику, сохранение bounded probes/live/metrics и неизменность salon/worker; адаптировать smoke/probes к ручному unlock без автоматических записей. Критерий: locked и unlocked различаются корректно, старые технические тесты изменены только по согласованному контракту, обычные smoke остаются read-only (service-runtime).
- [ ] 7.3 На тестовом dev стенде проверить миграции, API/worker/Vite по README, UI initialize/login/setup/staff, перезапуск/unlock; обновить README и AGENTS.md только фактически проверенными командами. Критерий: ./scripts/smoke-local.sh --project <test-project> PASS после unlock, реальный адресованный worker pong, отчёт с командами/cwd/результатами (project-launch, project-guidance).
- [ ] 7.4 На подтверждённом новом production sunrise-test-* project собрать и запустить полный стек без host runtime, вручную разблокировать, затем выполнить up -d --wait и ./scripts/smoke-prod.sh --project <test-project>. Критерий: PASS, UI работает через HTTPS, Secure cookie и переопределённые порты проверены, volume переживает пересоздание, процессы после fault tests восстановлены в finally; ничего не удалено автоматически (project-launch).
- [ ] 7.5 Проверить согласованный backup PostgreSQL+accounts.enc и restore только в отдельное тестовое окружение, включая импорт в пустую таблицу и конфликт непустой. Документировать команды/порядок/границы восстановления и безопасной остановки в README. Критерий: сохранены id/роль/hash/лимиты, сессии не восстановлены, старый пароль не импортирован поверх рабочего, фраза хранится отдельно (account-vault, project-guidance).

## 8. Сквозная приёмка

- [ ] 8.1 Выполнить ./scripts/check.sh из корня и отдельные guarded интеграционные проверки на тестовом стенде; критерий: pytest обоих сервисов, Ruff check/format, mypy, ESLint, Vitest, build и интеграционные сценарии PASS без запуска Playwright. FAIL/NOT RUN не скрываются и оставляют критерий открытым.
- [ ] 8.2 Завершить docs/account-access-validation.md: матрица ЛР1/ЛР3 → сценарий → RED/GREEN, таблица команда/cwd/PASS-FAIL-NOT RUN/причина-влияние, точные local/production команды и ограничения. Критерий: все сценарии specs имеют доказательство либо явно неподтверждены, ревью требований → тестов → кода → diff исключает расширение MVP/изменение чужих данных.
- [ ] 8.3 Проверить согласованность proposal/design/specs/tasks с реализацией, выполнить openspec validate add-account-registration-and-encrypted-export --strict и git diff --check. Критерий: PASS, только подтверждённые задачи отмечены, пользовательские изменения сохранены, приёмка завершена до синхронизации/архивации.

## Workflow follow-up

- После успешной реализации и приёмки синхронизировать delta specs с основными спецификациями соответствующим навыком; проверить сохранение независимых сервисов и оставшихся доменных правил.
- Архивировать завершённое изменение соответствующим навыком и проверить итоговые specs/архив; не редактировать старые архивы вручную.
