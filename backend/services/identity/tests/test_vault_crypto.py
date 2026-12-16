"""Independent vectors plus hostile snapshot validation."""

import importlib
from uuid import uuid4

import pytest
from Crypto.Cipher import AES
from Crypto.Hash import MD2


def sample():
    return {
        "format_version": 1,
        "installation_id": str(uuid4()),
        "revision": 1,
        "accounts": [
            {
                "id": str(uuid4()),
                "login": "ADMIN",
                "login_key": "admin",
                "role": "owner",
                "password_hash": "",
                "restriction_enabled": True,
                "manually_blocked": False,
                "blocked_until": None,
                "failed_password_attempts": 0,
                "failed_recovery_attempts": 0,
            }
        ],
        "recovery_events": [],
    }


def test_independent_vectors():
    assert MD2.new(b"abc").hexdigest() == "da853b0d3f88d99b30283a69e6ded6bb"
    key = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
    plain = bytes.fromhex("00112233445566778899aabbccddeeff")
    assert AES.new(key, AES.MODE_ECB).encrypt(plain).hex() == "69c4e0d86a7b0430d8cdb78070b4c55a"


def test_roundtrip_and_no_open_account_data():
    vault = importlib.import_module("app.vault")
    data = sample()
    encrypted = vault.encrypt_snapshot(data, "Synthetic vault phrase")
    assert b"ADMIN" not in encrypted and b"Synthetic vault phrase" not in encrypted
    assert vault.decrypt_snapshot(encrypted, "Synthetic vault phrase") == data
    with pytest.raises(ValueError):
        vault.decrypt_snapshot(encrypted, "wrong phrase")
    with pytest.raises(ValueError):
        vault.decrypt_snapshot(encrypted[:-1], "Synthetic vault phrase")


@pytest.mark.parametrize(
    "mutation",
    ["missing_owner", "duplicate", "invalid_hash", "invalid_role", "invalid_bool", "naive_date"],
)
def test_reject_invalid_snapshot(mutation):
    vault = importlib.import_module("app.vault")
    data = sample()
    account = data["accounts"][0]
    if mutation == "missing_owner":
        data["accounts"] = []
    if mutation == "duplicate":
        data["accounts"].append(dict(account))
    if mutation == "invalid_hash":
        account["password_hash"] = "plaintext"
    if mutation == "invalid_role":
        account["role"] = "superuser"
    if mutation == "invalid_bool":
        account["restriction_enabled"] = "false"
    if mutation == "naive_date":
        account["blocked_until"] = "2026-10-20T12:00:00"
    with pytest.raises(ValueError):
        vault.encrypt_snapshot(data, "Synthetic phrase")


def test_size_limit():
    vault = importlib.import_module("app.vault")
    with pytest.raises(ValueError):
        vault.decrypt_snapshot(b"X" * (16 * 1024 * 1024 + 1), "phrase")
