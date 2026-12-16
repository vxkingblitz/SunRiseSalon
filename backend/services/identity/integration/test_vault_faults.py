from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounts import AccountStore
from app.errors import AccessError
from app.models import Account

PHRASE = "Synthetic fault phrase"


def test_orphan_ciphertext_cleanup_under_exclusive_lock(scenario_url, tmp_path):
    orphan = tmp_path / ".accounts-stale.enc.tmp"
    orphan.write_bytes(b"ciphertext")
    store = AccountStore(scenario_url, tmp_path / "accounts.enc")
    try:
        store.start()
        assert not orphan.exists()
    finally:
        store.stop()


@pytest.mark.parametrize("stage", ["before_commit", "commit", "replace", "directory_fsync"])
def test_publication_fault_preserves_database_and_closes_access(
    scenario_url, tmp_path, monkeypatch, stage
):
    from app import accounts

    store = AccountStore(scenario_url, tmp_path / "accounts.enc")
    store.start()
    store.initialize(PHRASE, PHRASE)
    old_export = store.path.read_bytes()
    real_fsync = accounts.os.fsync
    calls = 0

    def fail_fsync(fd):
        nonlocal calls
        calls += 1
        if calls == (1 if stage == "before_commit" else 2):
            raise OSError("synthetic failure")
        return real_fsync(fd)

    def fail(*args, **kwargs):
        raise OSError("synthetic failure")

    try:
        with monkeypatch.context() as patch:
            if stage in {"before_commit", "directory_fsync"}:
                patch.setattr(accounts.os, "fsync", fail_fsync)
            elif stage == "replace":
                patch.setattr(accounts.os, "replace", fail)
            else:
                patch.setattr(Session, "commit", fail)
            with pytest.raises(AccessError) as error, store.transaction() as session:
                session.scalar(select(Account)).restriction_enabled = False
            assert error.value.status == 503 and store.state == "conflict"
        with Session(store.engine) as session:
            assert session.scalar(select(Account)).restriction_enabled == (
                stage in {"before_commit", "commit"}
            )
        if stage != "directory_fsync":
            assert store.path.read_bytes() == old_export
        assert not list(tmp_path.glob("*.tmp"))
        store.reconcile(PHRASE, True)
        assert store.state == "unlocked"
    finally:
        store.stop()


def test_concurrent_writes_are_not_lost(scenario_url, tmp_path):
    from app.vault import decrypt_snapshot

    store = AccountStore(scenario_url, tmp_path / "accounts.enc")
    store.start()
    try:
        store.initialize(PHRASE, PHRASE)

        def add(name):
            with store.transaction() as session:
                session.add(Account(login=name, login_key=name, role="master"))

        with ThreadPoolExecutor(2) as pool:
            list(pool.map(add, ["concurrent1", "concurrent2"]))
        data = decrypt_snapshot(store.path.read_bytes(), PHRASE)
        assert {a["login"] for a in data["accounts"]} == {"ADMIN", "concurrent1", "concurrent2"}
    finally:
        store.stop()
