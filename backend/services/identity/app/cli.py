"""Interactive local owner bootstrap and recovery; passwords never enter argv."""

import argparse
import getpass
import sys
import warnings

from pydantic import SecretStr, ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_engine
from app.employees import NewEmployee, NewPassword, set_password
from app.models import Employee
from app.security import hash_password


def owner_lock(db: Session) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(73512001)"))


def prompt_password() -> str:
    with warnings.catch_warnings():
        # Abort instead of getpass's fallback to an echoed stdin password.
        warnings.simplefilter("error", getpass.GetPassWarning)
        first = getpass.getpass("Пароль (12–128 символов): ")
        second = getpass.getpass("Повторите пароль: ")
    if first != second:
        raise ValueError("Пароли не совпадают")
    return NewPassword(password=SecretStr(first)).password.get_secret_value()


def create_owner(db: Session, login: str, display_name: str) -> bool:
    owner_lock(db)
    if db.scalars(select(Employee).where(Employee.role == "owner")).first():
        return False
    password = prompt_password()
    data = NewEmployee(
        login=login, display_name=display_name, role="master", password=SecretStr(password)
    )
    db.add(
        Employee(
            login=data.login,
            display_name=data.display_name,
            role="owner",
            password_hash=hash_password(password),
        )
    )
    db.commit()
    return True


def recover_owner(db: Session) -> bool:
    owner_lock(db)
    user = db.scalars(select(Employee).where(Employee.role == "owner").with_for_update()).first()
    if user is None:
        return False
    set_password(db, user, prompt_password())
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Управление первым владельцем SunRiseSalon")
    parser.add_argument("command", choices=["create-owner", "recover-owner"])
    args = parser.parse_args()
    try:
        with Session(get_engine()) as db:
            if args.command == "create-owner":
                owner_lock(db)
                if db.scalars(select(Employee).where(Employee.role == "owner")).first():
                    print("Владелец уже существует; данные сохранены.")
                    return 0
                result = create_owner(db, input("Логин: "), input("Имя: "))
            else:
                result = recover_owner(db)
        print("Готово." if result else "Владелец не найден.")
        return 0 if result else 1
    except (ValidationError, ValueError):
        print("Проверьте логин, имя и пароль; пароль 12–128 символов.", file=sys.stderr)
    except (SQLAlchemyError, OSError):
        print("Операция не выполнена: проверьте БД и миграции.", file=sys.stderr)
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        print("Операция отменена.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
