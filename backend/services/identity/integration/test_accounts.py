"""Assertions run only after the Docker test-target guard succeeds."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError


def test_account_tables_exist(database_url):
    engine = create_engine(database_url)
    try:
        assert {"accounts", "sessions", "recovery_events", "vault_state"} <= set(
            inspect(engine).get_table_names()
        )
    finally:
        engine.dispose()


def test_unique_login_and_owner_constraints(database_url):
    from sqlalchemy.orm import Session

    from app.models import Account
    from app.passwords import normalize_login

    engine = create_engine(database_url)
    try:
        with Session(engine) as session:
            with session.begin():
                name, key = normalize_login("ConstraintMaster")
                session.add(Account(login=name, login_key=key, role="master"))
                session.flush()
                with pytest.raises(IntegrityError), session.begin_nested():
                    session.add(Account(login="constraintmaster", login_key=key, role="manager"))
                    session.flush()
                with pytest.raises(IntegrityError), session.begin_nested():
                    session.add(Account(login="OtherOwner", login_key="otherowner", role="owner"))
                    session.flush()
                session.rollback()
    finally:
        engine.dispose()


def test_bootstrap_once_and_exclusive_owner(database_url, tmp_path):
    from app.accounts import AccountStore

    path = tmp_path / "accounts.enc"
    first = AccountStore(database_url, path)
    second = AccountStore(database_url, path)
    try:
        first.start()
        assert first.state == "initialize_required"
        with first.engine.connect() as connection:
            rows = connection.execute(
                text("SELECT login, role, password_hash, restriction_enabled FROM accounts")
            ).all()
        assert rows == [("ADMIN", "owner", "", True)]
        with ThreadPoolExecutor(1) as pool:
            pool.submit(second.start).result()
        assert second.state == "unavailable"
    finally:
        second.stop()
        first.stop()
