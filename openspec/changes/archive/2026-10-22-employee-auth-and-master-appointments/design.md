## Context

См. proposal.md. Проверены app/main.py, db.py, settings.py обоих сервисов, начальные пустые Alembic revisions, технические pytest, frontend router/status/Vitest, proxy Vite/Nginx и scripts/check.sh. Доменных таблиц и ORM session factory нет. В текущих health-тестах зафиксировано отсутствие прикладных endpoints; это ожидание нужно изменить согласно новому контракту, сохранив проверки readiness и недоступности посторонних API.

## Goals / Non-Goals

**Goals:** независимые БД, серверные роли, отзываемые сессии, постоянная read-модель записей, настоящие формы и отрицательные проверки.

**Non-Goals:** создание записей и lifecycle, редактирование ролей/удаление сотрудников, личные кабинеты клиентов, фоновые задачи. Не заполнять production демонстрационными записями.

## Decisions

1. **Сессии.** Согласованные пользователем 12 часов абсолютного срока. Случайный токен 32 bytes в HttpOnly cookie `sunrise_session`, Path=/api, SameSite=Strict; в БД только SHA-256 токена, user_id, expires_at. CSRF secret выдаётся отдельно и проверяется на изменяющих запросах; /auth/me позволяет восстановить его после перезагрузки. Cookie Secure задаётся окружением и принудительно включён в production Compose. Разрешённые Origin задаются окружением, доверие к произвольному Forwarded/Host не используется. Вход тоже проверяет Origin. JWT отклонён из-за потребности немедленного отзыва. Redis остаётся только брокером.

2. **Пароли/пользователи.** UUID, уникальный нормализованный ASCII login 3–64 (буквы/цифры/._-), display_name 1–100, роль master/admin/owner, active. Пароли 12–128 символов без trim. `hashlib.scrypt` N=2^17,r=8,p=1, случайная соль 16 bytes, constant-time comparison. Неизвестный логин проверяется с dummy-хешем той же сложности. Решение опирается на [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) и [Python hashlib](https://docs.python.org/3.13/library/hashlib.html#hashlib.scrypt); новых пакетов нет. Проверить поддержку scrypt и память в контейнере. CLI getpass с повтором, advisory transaction lock для гонки первого владельца; recover-owner ищет единственного владельца, сохраняет его id/логин и отзывает сессии. Смена собственного пароля завершает текущий вход. API сброса другого владельца запрещён.

3. **Доступ между сервисами.** salon пересылает opaque cookie в identity `/internal/auth/introspect` с отдельным секретом `IDENTITY_SERVICE_TOKEN`, минимум 32 символа. Оба сервиса получают только этот ключ и собственные credentials. Стандартный urllib, redirect запрещён, фиксированный конфигурационный URL, timeout 2 секунды, без кэша профиля; 401 передаётся как 401, сетевые ошибки/невалидный контракт — безопасный 503. Внешний proxy блокирует /api/identity/internal/. Общего Python workspace и доступа к чужой БД нет.

4. **Постоянная read-модель.** salon хранит master_refs с локальным bigint id и уникальным identity UUID, appointments с UUID, FK master_ref, снимками client_name/service_name и timezone-aware starts_at/ends_at. Снимки нужны для минимального автономного просмотра; нормализованные клиенты/услуги и изменяющий API проектируются отдельно. Все существующие строки занимают время, статусов нет. EXCLUDE USING gist по `int8range(master_ref, master_ref, '[]') WITH &&` и `tstzrange(starts_at, ends_at, '[)') WITH &&` обеспечивает запрет пересечений без btree_gist и новых зависимостей. CHECK end>start, непустые имена, индексы FK/времени. Не объявлять просмотр записей историей завершённых визитов.

5. **API/UI.** Paths спецификаций указаны относительно сервисов, браузер использует /api/identity и /api/salon. Списки: {items,total}, limit/offset, users по login/id, appointments по starts_at/id. Полные контракты — в delta specs. Pinia хранит профиль/CSRF только в памяти, router восстанавливает /auth/me только для защищённых страниц. Существующая страница / остаётся технической, вход /login, рабочая навигация после входа. Общие safe JSON ошибки, FastAPI validation handler удаляет input/ctx из ошибок с секретами. UI с русскими подписями, доступными label, блокировкой submit, пагинацией и временем UTC+3.

6. **Проверки.** Сначала тесты и подтверждённый RED, затем код и GREEN. Обычные unit/API тесты используют изолированную тестовую БД SQLite с dependency override для прикладных операций; они не доказывают PostgreSQL exclusion/конкуренцию. Отдельные integration assertions пишутся до запуска стенда, выполняются только в подтверждённом новом sunrise-test-* с проверками guard из README; direct SQL и две транзакции проверяют ограничения. Frontend Vitest проверяет роли, формы, ошибки и восстановление сессии. Playwright не вызывается. Недоступный runtime — NOT RUN, а не RED. Ревью: требования → тесты/RED/GREEN → код → diff/границы.

## Risks / Trade-offs

- Нет источника записей через UI → на новой БД корректный пустой экран; тестовые записи только в синтетических fixtures, без production seed.
- Синхронная introspection добавляет запрос → строгий timeout, fail closed; отказ identity проверять на тестовом окружении с восстановлением в finally.
- scrypt использует около 128 MiB на проверку → ограничить одновременно выполняемые проверки на процесс и проверить лимиты runtime, не ослаблять алгоритм ради тестов.
- Локальный HTTP → Secure отключается только локальным явным env, production всегда HTTPS/Secure.
- Неизвестная доступность Docker/toolchain → обязательные непроверенные задачи остаются открытыми, никаких автоматических очисток volumes.

## Migration Plan

Новые revisions после identity_0001/salon_0001, без изменения bootstrap. Оператор делает backup и по одному `alembic upgrade head` в каждом сервисе, затем CLI create-owner в identity, затем API/worker/frontend. API не мигрируют сами. Конфигурацию секретов добавить в .env.example и Compose без вывода реальных значений. На повторном запуске данные/владелец сохраняются. Откат приложения — остановка новых процессов, восстановление совместимой версии после оценки схемы; downgrade с удалением таблиц только по явному разрешению и backup, автоматически не выполнять.

## Acceptance

Критерий завершения: сценарии трёх domain delta specs и двух обновлённых infrastructure specs, ordinary suite, frontend build, миграции и локальный полный production Compose build/start/smoke подтверждены. README/AGENTS и docs содержат фактические команды и PASS/FAIL/NOT RUN. Неподтверждённые инфраструктурные проверки не закрывают задачи. После завершения — sync specs и archive по проектному процессу.
