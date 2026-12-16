"""Storage lifecycle and recovery are tested on guarded PostgreSQL."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounts import AccountStore
from app.models import Account

PHRASE = "Synthetic vault passphrase"


def test_initialize_restart_and_cooldown(scenario_url, tmp_path):
    path = tmp_path / "accounts.enc"
    store = AccountStore(scenario_url, path)
    store.start()
    try:
        assert store.state == "initialize_required"
        store.initialize(PHRASE, PHRASE)
        assert store.state == "unlocked" and path.exists()
        assert b"ADMIN" not in path.read_bytes()
    finally:
        store.stop()
    store = AccountStore(scenario_url, path)
    store.start()
    try:
        for expected in (401, 401, 423):
            with pytest.raises(Exception) as error:
                store.unlock("wrong")
            assert error.value.status == expected
        store.stop()
        store = AccountStore(scenario_url, path)
        store.start()
        with pytest.raises(Exception) as error:
            store.unlock(PHRASE)
        assert error.value.status == 423
        store.clock = lambda: datetime.now(UTC) + timedelta(minutes=16)
        store.unlock(PHRASE)
        assert store.state == "unlocked"
    finally:
        store.stop()


def test_conflict_never_imports_over_database(scenario_url, tmp_path):
    store = AccountStore(scenario_url, tmp_path / "accounts.enc")
    store.start()
    try:
        store.initialize(PHRASE, PHRASE)
        old_export = store.path.read_bytes()
        with Session(store.engine) as session, session.begin():
            admin = session.scalar(select(Account))
            admin.restriction_enabled = False
        store.stop()
        # Simulate an old copied export after shutdown, which normally saves current state.
        store.path.write_bytes(old_export)
        store = AccountStore(scenario_url, store.path)
        store.start()
        with pytest.raises(Exception) as error:
            store.unlock(PHRASE)
        assert error.value.status == 409 and store.state == "conflict"
        with Session(store.engine) as session:
            assert session.scalar(select(Account)).restriction_enabled is False
        store.reconcile(PHRASE, True)
        assert store.state == "unlocked"
    finally:
        store.stop()


def test_import_only_into_empty_database(scenario_url, tmp_path, database_url):
    # The fixture creates one fresh schema; create a second independent fresh one
    # through the same guarded PostgreSQL role, preserving all previous data.
    from uuid import uuid4

    from sqlalchemy import create_engine, text

    from app.models import Base

    path = tmp_path / "accounts.enc"
    source = AccountStore(scenario_url, path)
    source.start()
    try:
        source.initialize(PHRASE, PHRASE)
        with Session(source.engine) as session:
            original_id = session.scalar(select(Account.id))
    finally:
        source.stop()
    schema = "acceptance_" + uuid4().hex
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine.dispose()
    url = database_url.set(query={"options": f"-csearch_path={schema}"})
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    engine.dispose()
    target = AccountStore(url, path)
    target.start()
    try:
        target.unlock(PHRASE)
        with Session(target.engine) as session:
            assert session.scalar(select(Account.id)) == original_id
    finally:
        target.stop()
