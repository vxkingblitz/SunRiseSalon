"""Local demo data. Run from the root with the existing salon Python environment."""

import argparse
import getpass
import os
import runpy
import sys
import warnings
from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import psycopg
from dotenv import dotenv_values
from sqlalchemy import URL
from test_target import validate_target

ROOT = Path(__file__).resolve().parents[1]
SALON_TZ = timezone(timedelta(hours=3))
EMPLOYEES = (
    ("demo.admin", "Демо Администратор", "admin"),
    ("demo.master1", "Демо Мастер 1", "master"),
    ("demo.master2", "Демо Мастер 2", "master"),
    ("demo.master3", "Демо Мастер 3", "master"),
)
SERVICES = ((10, "Стрижка", 60), (13, "Окрашивание", 90), (16, "Укладка", 45))


def target_urls(project):
    if project == os.environ.get("TEST_COMPOSE_PROJECT"):
        return validate_target(os.environ)
    config = dotenv_values(ROOT / ".env") | dict(os.environ)
    target = {"TEST_COMPOSE_PROJECT": project}
    for service in ("identity", "salon"):
        password = config.get(service.upper() + "_DB_PASSWORD")
        if not password:
            raise ValueError("Не задан собственный пароль БД сервиса")
        url = URL.create(
            "postgresql+psycopg",
            username=service + "_app",
            password=password,
            host="127.0.0.1",
            port=int(config.get("DB_PORT", "5432")),
            database=service,
        )
        target["TEST_" + service.upper() + "_DATABASE_URL"] = url.render_as_string(
            hide_password=False
        )
    return validate_target(target, require_test=False)


def connect(url):
    return psycopg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False),
        connect_timeout=3,
    )


def prompt_password():
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("Пароль новых демо-сотрудников (12–128 символов): ")
        confirmation = getpass.getpass("Повторите пароль: ")
    if password != confirmation or not 12 <= len(password) <= 128:
        raise ValueError("Пароли должны совпадать и содержать 12–128 символов")
    return password


def seed(urls, first_day, days, dry_run):
    added_users = added_appointments = existing_appointments = conflicts = 0
    with connect(urls["identity"]) as identity, connect(urls["salon"]) as salon:
        for service, db in (("identity", identity), ("salon", salon)):
            if db.execute("SELECT version_num FROM alembic_version").fetchone() != (
                service + "_0002",
            ):
                raise ValueError("Сначала примените миграции обоих сервисов")
        # Serialize seed invocations, without changing application transactions.
        if not dry_run:
            identity.execute("SELECT pg_advisory_xact_lock(73512002)")
            salon.execute("SELECT pg_advisory_xact_lock(73512002)")
        missing = []
        masters = []
        for login, name, role in EMPLOYEES:
            employee_id = uuid5(NAMESPACE_URL, "sunrise-demo/employee/" + login)
            found = identity.execute(
                "SELECT id, role, active FROM employees WHERE login=%s", (login,)
            ).fetchone()
            if found and found != (employee_id, role, True):
                raise ValueError(
                    "Демо-логин занят другой или изменённой учётной записью"
                )
            if not found:
                missing.append((employee_id, login, name, role))
            if role == "master":
                masters.append((employee_id, login))
        if missing and not dry_run:
            password = prompt_password()
            hash_password = runpy.run_path(
                str(ROOT / "backend/services/identity/app/security.py")
            )["hash_password"]
            for employee_id, login, name, role in missing:
                identity.execute(
                    "INSERT INTO employees (id, login, display_name, role, active, password_hash) "
                    "VALUES (%s,%s,%s,%s,true,%s)",
                    (employee_id, login, name, role, hash_password(password)),
                )
            # Separate databases: a retry can safely complete the salon phase.
            identity.commit()
        added_users = len(missing)
        for employee_id, login in masters:
            ref = salon.execute(
                "SELECT id FROM master_refs WHERE identity_id=%s", (employee_id,)
            ).fetchone()
            if ref is None and not dry_run:
                ref = salon.execute(
                    "INSERT INTO master_refs (identity_id) VALUES (%s) "
                    "ON CONFLICT (identity_id) DO NOTHING RETURNING id",
                    (employee_id,),
                ).fetchone()
                if ref is None:
                    ref = salon.execute(
                        "SELECT id FROM master_refs WHERE identity_id=%s",
                        (employee_id,),
                    ).fetchone()
            for offset in range(days):
                day = first_day + timedelta(days=offset)
                for slot, (hour, service, duration) in enumerate(SERVICES, start=1):
                    appointment_id = uuid5(
                        NAMESPACE_URL, f"sunrise-demo/appointment/{login}/{day}/{hour}"
                    )
                    if salon.execute(
                        "SELECT 1 FROM appointments WHERE id=%s", (appointment_id,)
                    ).fetchone():
                        existing_appointments += 1
                        continue
                    start = datetime.combine(day, time(hour), SALON_TZ).astimezone(UTC)
                    end = start + timedelta(minutes=duration)
                    if (
                        ref
                        and salon.execute(
                            "SELECT 1 FROM appointments WHERE master_ref=%s "
                            "AND starts_at < %s AND ends_at > %s LIMIT 1",
                            (ref[0], end, start),
                        ).fetchone()
                    ):
                        conflicts += 1
                        continue
                    if not dry_run:
                        salon.execute(
                            "INSERT INTO appointments "
                            "(id, master_ref, client_name, service_name, starts_at, ends_at) "
                            "VALUES (%s,%s,%s,%s,%s,%s)",
                            (
                                appointment_id,
                                ref[0],
                                f"Демо Клиент {offset + 1}-{slot}",
                                service,
                                start,
                                end,
                            ),
                        )
                    added_appointments += 1
    print(
        f"{'Будут добавлены' if dry_run else 'Добавлены'}: "
        f"сотрудников {added_users}, записей {added_appointments}. "
        f"Уже есть: {existing_appointments}; занятое время пропущено: {conflicts}."
    )
    print("Логины: " + ", ".join(employee[0] for employee in EMPLOYEES))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Заполнить локальную БД демо-данными салона"
    )
    parser.add_argument(
        "--project", default=os.environ.get("TEST_COMPOSE_PROJECT", "sunrise-dev")
    )
    parser.add_argument(
        "--date", type=date.fromisoformat, default=datetime.now(SALON_TZ).date()
    )
    parser.add_argument("--days", type=int, default=5)
    parser.add_argument(
        "--dry-run", action="store_true", help="Показать план без записи в БД"
    )
    args = parser.parse_args(argv)
    if not 1 <= args.days <= 31:
        parser.error("--days должен быть от 1 до 31")
    try:
        seed(target_urls(args.project), args.date, args.days, args.dry_run)
    except (ValueError, psycopg.Error, OSError, EOFError, getpass.GetPassWarning):
        print(
            "Заполнение не выполнено: проверьте project, пароли БД, миграции и ввод пароля. "
            "Существующие данные не перезаписываются; повторный запуск дозаполнит пропуски.",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        print("Заполнение отменено.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
