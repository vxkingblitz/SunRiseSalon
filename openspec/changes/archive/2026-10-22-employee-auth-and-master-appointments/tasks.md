## 1. Контракты

- [x] 1.1 Проверить согласованность proposal/design/пяти delta specs и `openspec validate employee-auth-and-master-appointments --strict`; критерий: PASS, решения авторизации соответствуют подтверждению пользователя.

## 2. Identity

- [x] 2.1 Написать API/CLI тесты employee-auth и employee-directory, подтвердить RED на runnable окружении; критерий: тесты падают из-за отсутствия новых контрактов, а не инструментов.
- [x] 2.2 Реализовать модели, миграцию, сессии, права, создание/список, смену/сброс пароля и CLI; критерий: GREEN тестов 2.1 и неизменная работоспособность технических endpoints.

## 3. Salon

- [x] 3.1 Написать тесты master-appointments и PostgreSQL integration assertions до запуска инфраструктуры; критерий: подтверждённый API RED, SQL assertions покрывают смежность/пересечения/конкуренцию и UTC+3.
- [x] 3.2 Реализовать read-модель, миграцию, introspection и чтение с изоляцией; критерий: GREEN API тестов и отсутствие изменяющих endpoints.
- [x] 3.3 На healthy новом sunrise-test-* проверить миграции и SQL-конкуренцию с guard, не удаляя данные; критерий: PASS, иначе задача открыта с NOT RUN.

## 4. Frontend

- [x] 4.1 Написать Vitest для входа/восстановления/выхода, закрытой регистрации, списка, прав и своих записей; критерий: RED бизнес-контрактов на runnable Vitest.
- [x] 4.2 Реализовать русские экраны, Pinia, router guards, CSRF, пагинацию, ошибки и UTC+3; критерий: GREEN тестов 4.1 и сохранность status page.

## 5. Проверки и приёмка

- [x] 5.1 Выполнить pytest, Ruff check/format, mypy обоих сервисов, ESLint, Vitest и build; критерий: PASS всего ordinary набора, Playwright не запускался.
- [x] 5.2 Проверить host API, CLI, frontend и read-only smoke-local; критерий: PASS на подтверждённом окружении с сохранением данных.
- [x] 5.3 Проверить полный локальный production Compose build/start/migrations/bootstrap/smoke и Secure-cookie, отзыв доступа/отказ identity на тестовом project с восстановлением в finally; критерий: PASS, volumes не удалены.
- [x] 5.4 Обновить README, AGENTS, .env.example/Compose и docs с точными командами и PASS/FAIL/NOT RUN; провести ревью требований → тестов → кода → diff; критерий: отчёт соответствует фактам, незакрытые проверки явно отмечены.
- [x] 5.5 После подтверждения всех критериев синхронизировать domain specs и архивировать изменение; критерий: OpenSpec validation PASS, архив без незакрытых задач.
