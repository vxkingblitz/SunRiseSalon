"""Single-process account store; PostgreSQL is the source of truth."""

import logging
import os
import tempfile
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from math import ceil
from pathlib import Path
from typing import Any

from sqlalchemy import URL, Connection, create_engine, delete, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.errors import AccessError
from app.models import Account, AuthSession, RecoveryEvent, VaultState
from app.passwords import hash_password, verify_password
from app.vault import (
    MAX_SIZE,
    Snapshot,
    canonical_snapshot,
    decrypt_snapshot,
    encrypt_with_key,
    phrase_key,
)

logger = logging.getLogger(__name__)
OWNER_LOCK = 18700031


class AccountStore:
    def __init__(self, database_url: URL, path: Path):
        self.engine = create_engine(database_url, connect_args={"connect_timeout": 3})
        self.path = path
        self.state = "unavailable"
        self.lock = threading.RLock()
        self.owner: Connection | None = None
        self.key: bytes | None = None
        self.clock: Callable[[], datetime] = lambda: datetime.now(UTC)

    def start(self) -> None:
        try:
            owner = self.engine.connect()
            if not owner.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": OWNER_LOCK}):
                owner.close()
                return
            owner.commit()
            self.owner = owner
            for orphan in self.path.parent.glob(".accounts-*.enc.tmp"):
                orphan.unlink()
            with Session(self.engine) as session, session.begin():
                state = session.get(VaultState, 1)
                if state is None:
                    state = VaultState(id=1)
                    session.add(state)
                session.execute(delete(AuthSession))
                accounts = list(session.scalars(select(Account)))
                if not accounts and not self.path.exists():
                    session.add(Account(login="ADMIN", login_key="admin", role="owner"))
                self.state = (
                    "locked"
                    if self.path.exists()
                    else ("conflict" if state.phrase_hash else "initialize_required")
                )
        except (SQLAlchemyError, OSError):
            logger.error("Identity store unavailable; check database and migrations")
            self.state = "unavailable"
            self.stop()

    def stop(self) -> None:
        if self.state == "unlocked" and self.key is not None:
            try:
                with self.transaction():
                    pass
            except AccessError:
                logger.error("Account export could not be saved at shutdown")
        self.key = None
        self.state = "unavailable"
        if self.owner is not None:
            try:
                self.owner.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": OWNER_LOCK})
                self.owner.commit()
            except SQLAlchemyError:
                pass
            self.owner.close()
            self.owner = None
        self.engine.dispose()

    def check_owner(self) -> None:
        if self.owner is None:
            raise AccessError(503, "store_unavailable")
        try:
            # This connection must never reconnect silently: ownership is lost
            # with its PostgreSQL session, even if a new connection would work.
            if self.owner.invalidated:
                raise AccessError(503, "store_unavailable")
            self.owner.execute(text("SELECT 1"))
            self.owner.commit()
        except (SQLAlchemyError, AccessError):
            self.state = "unavailable"
            self.key = None
            raise AccessError(503, "store_unavailable") from None

    @contextmanager
    def transaction(self, *, export: bool = True, unlocked: bool = True) -> Iterator[Session]:
        with self.lock:
            self.check_owner()
            if unlocked and self.state != "unlocked":
                raise AccessError(503, "vault_locked")
            with Session(self.engine, expire_on_commit=False) as session:
                error: AccessError | None = None
                try:
                    session.scalar(select(VaultState).where(VaultState.id == 1).with_for_update())
                    try:
                        yield session
                    except AccessError as pending:
                        if not pending.persist:
                            raise
                        error = pending
                    if export:
                        self.publish(session)
                    else:
                        session.commit()
                except (OSError, SQLAlchemyError):
                    session.rollback()
                    self.state = "conflict"
                    raise AccessError(503, "vault_sync_failed") from None
                if error is not None:
                    raise error

    def snapshot(self, session: Session) -> dict[str, Any]:
        session.flush()
        meta = session.get(VaultState, 1)
        if meta is None:
            raise AccessError(503, "store_unavailable")
        return {
            "format_version": 1,
            "installation_id": meta.installation_id,
            "revision": meta.revision,
            "accounts": [
                {column.name: getattr(account, column.name) for column in Account.__table__.columns}
                for account in session.scalars(select(Account).order_by(Account.id))
            ],
            "recovery_events": [
                {
                    column.name: getattr(event, column.name)
                    for column in RecoveryEvent.__table__.columns
                }
                for event in session.scalars(select(RecoveryEvent).order_by(RecoveryEvent.id))
            ],
        }

    def publish(self, session: Session) -> None:
        if self.key is None:
            raise AccessError(503, "vault_locked")
        meta = session.get(VaultState, 1)
        if meta is None:
            raise AccessError(503, "store_unavailable")
        meta.revision += 1
        payload = encrypt_with_key(self.snapshot(session), self.key)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix=".accounts-", suffix=".enc.tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            session.commit()
            os.replace(temp, self.path)
            directory = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

    def initialize(self, phrase: str, confirmation: str) -> None:
        with self.lock:
            if self.state != "initialize_required" or self.path.exists():
                raise AccessError(409, "already_initialized")
            if phrase != confirmation:
                raise AccessError(422, "confirmation_mismatch")
            self.key = phrase_key(phrase)
            with self.transaction(unlocked=False) as session:
                meta = session.get(VaultState, 1)
                assert meta is not None
                if meta.phrase_hash:
                    raise AccessError(409, "already_initialized")
                meta.phrase_hash = hash_password(phrase)
            self.state = "unlocked"

    def unlock_limit(self, meta: VaultState) -> None:
        if meta.unlock_blocked_until is not None:
            remaining = (meta.unlock_blocked_until - self.clock()).total_seconds()
            if remaining > 0:
                raise AccessError(423, "vault_blocked", ceil(remaining))
            meta.unlock_blocked_until = None
            meta.failed_unlock_attempts = 0

    def wrong_phrase(self, meta: VaultState) -> None:
        meta.failed_unlock_attempts += 1
        if meta.failed_unlock_attempts >= 3:
            meta.unlock_blocked_until = self.clock() + timedelta(minutes=15)
            raise AccessError(423, "vault_blocked", 900, persist=True)
        raise AccessError(401, "invalid_vault", persist=True)

    def read_snapshot(self, phrase: str) -> dict[str, Any]:
        with self.path.open("rb") as stream:
            return decrypt_snapshot(stream.read(MAX_SIZE + 1), phrase)

    def unlock(self, phrase: str) -> None:
        with self.lock:
            if self.state not in {"locked", "conflict"}:
                raise AccessError(409, "invalid_vault_state")
            with self.transaction(export=False, unlocked=False) as session:
                meta = session.get(VaultState, 1)
                assert meta is not None
                self.unlock_limit(meta)
                try:
                    data = self.read_snapshot(phrase)
                except ValueError:
                    self.wrong_phrase(meta)
                    raise AssertionError("unreachable") from None
                except OSError:
                    self.state = "conflict"
                    raise AccessError(409, "vault_conflict") from None
                if meta.phrase_hash and not verify_password(phrase, meta.phrase_hash):
                    self.wrong_phrase(meta)
                if session.scalar(select(Account.id).limit(1)) is None:
                    snapshot = Snapshot.model_validate(data)
                    for account in snapshot.accounts:
                        session.add(Account(**account.model_dump()))
                    session.flush()
                    for event in snapshot.recovery_events:
                        session.add(RecoveryEvent(**event.model_dump()))
                    meta.installation_id = snapshot.installation_id
                    meta.revision = snapshot.revision
                    meta.phrase_hash = hash_password(phrase)
                elif canonical_snapshot(self.snapshot(session)) != canonical_snapshot(data):
                    self.state = "conflict"
                    raise AccessError(409, "vault_conflict")
                meta.failed_unlock_attempts = 0
                meta.unlock_blocked_until = None
            self.key = phrase_key(phrase)
            self.state = "unlocked"

    def reconcile(self, phrase: str, confirmation: bool) -> None:
        with self.lock:
            if self.state != "conflict":
                raise AccessError(409, "invalid_vault_state")
            if not confirmation:
                raise AccessError(422, "confirmation_required")
            # Failed phrase counters commit without rewriting the closed file.
            with self.transaction(export=False, unlocked=False) as session:
                meta = session.get(VaultState, 1)
                assert meta is not None
                self.unlock_limit(meta)
                if not meta.phrase_hash or not verify_password(phrase, meta.phrase_hash):
                    self.wrong_phrase(meta)
                meta.failed_unlock_attempts = 0
                meta.unlock_blocked_until = None
            self.key = phrase_key(phrase)
            with self.transaction(unlocked=False):
                pass
            self.state = "unlocked"
