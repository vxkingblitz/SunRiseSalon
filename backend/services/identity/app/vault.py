"""Versioned educational AES-ECB/MD2 export; plaintext never touches disk."""

import json
from typing import Any, Self
from uuid import UUID

from Crypto.Cipher import AES
from Crypto.Hash import MD2
from Crypto.Util.Padding import pad, unpad
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.passwords import normalize_login, valid_hash

MAGIC = b"SUNRISE-ACCOUNTS\x00\x01"
MAX_SIZE = 16 * 1024 * 1024


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    @field_validator("*", mode="before", check_fields=False)
    @classmethod
    def validate_ids(cls, value: Any, info: Any) -> Any:
        if info.field_name in {"id", "account_id", "installation_id"}:
            if not isinstance(value, str) or str(UUID(value)) != value:
                raise ValueError("invalid_id")
        return value


class SnapshotAccount(StrictModel):
    id: str
    login: str
    login_key: str
    role: str
    password_hash: str
    restriction_enabled: bool
    manually_blocked: bool
    blocked_until: AwareDatetime | None = Field(strict=False)
    failed_password_attempts: int = Field(ge=0, le=3)
    failed_recovery_attempts: int = Field(ge=0, le=3)

    @model_validator(mode="after")
    def validate_account(self) -> Self:
        name, key = normalize_login(self.login)
        if name != self.login or key != self.login_key:
            raise ValueError("invalid_login_key")
        if self.role not in {"owner", "manager", "master"}:
            raise ValueError("invalid_role")
        if (self.role == "owner") != (key == "admin"):
            raise ValueError("invalid_owner")
        if self.role == "owner" and (self.login != "ADMIN" or self.manually_blocked):
            raise ValueError("invalid_owner")
        if self.password_hash and not valid_hash(self.password_hash):
            raise ValueError("invalid_hash")
        return self


class SnapshotEvent(StrictModel):
    id: str
    account_id: str
    occurred_at: AwareDatetime = Field(strict=False)


class Snapshot(StrictModel):
    format_version: int
    installation_id: str
    revision: int = Field(ge=0)
    accounts: list[SnapshotAccount]
    recovery_events: list[SnapshotEvent]

    @model_validator(mode="after")
    def validate_snapshot(self) -> Self:
        ids = {a.id for a in self.accounts}
        keys = {a.login_key for a in self.accounts}
        if self.format_version != 1 or len(ids) != len(self.accounts) or len(keys) != len(ids):
            raise ValueError("invalid_snapshot")
        if sum(a.role == "owner" for a in self.accounts) != 1:
            raise ValueError("invalid_owner")
        if any(e.account_id not in ids for e in self.recovery_events):
            raise ValueError("invalid_event")
        if len({e.id for e in self.recovery_events}) != len(self.recovery_events):
            raise ValueError("duplicate_event")
        return self


def canonical_snapshot(data: dict[str, Any]) -> bytes:
    validated = Snapshot.model_validate(data).model_dump(mode="json")
    validated["accounts"].sort(key=lambda a: a["id"])
    validated["recovery_events"].sort(key=lambda e: e["id"])
    return json.dumps(validated, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def phrase_key(phrase: str) -> bytes:
    if not phrase or len(phrase.encode("utf-8")) > 1024:
        raise ValueError("invalid_phrase")
    return MD2.new(phrase.encode("utf-8")).digest()


def encrypt_snapshot(data: dict[str, Any], phrase: str) -> bytes:
    return encrypt_with_key(data, phrase_key(phrase))


def encrypt_with_key(data: dict[str, Any], key: bytes) -> bytes:
    payload = MAGIC + AES.new(key, AES.MODE_ECB).encrypt(pad(canonical_snapshot(data), 16))
    if len(payload) > MAX_SIZE:
        raise ValueError("vault_too_large")
    return payload


def decrypt_snapshot(payload: bytes, phrase: str) -> dict[str, Any]:
    try:
        if len(payload) > MAX_SIZE or not payload.startswith(MAGIC):
            raise ValueError("invalid_vault")
        plain = unpad(AES.new(phrase_key(phrase), AES.MODE_ECB).decrypt(payload[len(MAGIC) :]), 16)
        decoded = json.loads(plain)
        canonical_snapshot(decoded)
        return dict(decoded)
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise ValueError("invalid_vault") from None
