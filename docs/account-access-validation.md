# Проверка управления доступом (в процессе реализации)

Изменение: `add-account-registration-and-encrypted-export`. Полная приёмка пока не завершена.
Текущая рабочая production-инсталляция не изменяется. Тестовый проект:
`sunrise-test-accounts-20261020`, новые volume/labels подтверждены перед созданием,
PostgreSQL 127.0.0.1:55439, Redis 127.0.0.1:56389. Секреты только в закрытом
каталоге /tmp/sunrise-accounts-test, не в репозитории. Volumes не удаляются.

| Команда | Рабочий каталог | Результат | Причина и влияние |
| --- | --- | --- | --- |
| uv lock; uv sync --locked | backend/services/identity | PASS | Добавлена только pycryptodome 3.23.0; после DNS-ошибки загрузка выполнена с разрешённой сетью |
| python -c 'import sys; from Crypto.Cipher import AES; from Crypto.Hash import MD2; print(sys.version)' | корень, Python identity .venv | PASS | Python 3.13.16, AES/MD2 импортируются |
| pytest integration/test_accounts.py::test_account_tables_exist -q | backend/services/identity | RED → GREEN | На healthy guarded PostgreSQL до миграции отсутствуют четыре таблицы, после миграции assertion проходит |
| pytest tests/test_password_policy.py -q | backend/services/identity | RED → GREEN | Сначала отсутствует app.passwords (не SQL RED), затем 16 проверок политики/хешей проходят |
| alembic upgrade head (дважды) | backend/services/identity, тестовый DATABASE_URL | PASS | Новая identity_0002, повторный запуск успешен |
| pytest integration/test_accounts.py -q | backend/services/identity | PASS | 3 проверки: таблицы, уникальность/owner, bootstrap и эксклюзивность процесса |

Команды к тестовому PostgreSQL запускались через локальный временный runner,
который передаёт TEST_* из /tmp, не выводит credentials, а conftest проверяет Docker
labels/volume/health/loopback-порт через scripts/test_target.py. Первый неудачный
старт стенда (неверное имя POSTGRES_PASSWORD) — NOT RUN, не RED контракта;
исправлен без удаления volume.

| pytest tests -q | backend/services/identity | PASS | 38 тестов; ASGI внутри sandbox завис, повтор вне sandbox успешен |
| ruff check .; ruff format --check .; mypy app | backend/services/identity | PASS | 19 файлов, 8 модулей app |

Оставшиеся API/UI/vault/fault/production проверки — NOT RUN до реализации соответствующих задач.
Playwright не запускался.
