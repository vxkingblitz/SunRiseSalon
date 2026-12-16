"""Password policy is a domain contract, independent of storage."""

import importlib

import pytest


@pytest.mark.parametrize("value", ["Abcdefga", "12345678", "АаБбВвГг"])
def test_valid_distinct_characters(value):
    policy = importlib.import_module("app.passwords")
    policy.validate_password(value, True)


@pytest.mark.parametrize(
    "value", ["1234567", "a" * 33, "AbcdefgA", "Abcdefg ", "Abcdefg\t", "Abcdefg\u00a0"]
)
def test_invalid_passwords(value):
    policy = importlib.import_module("app.passwords")
    with pytest.raises(ValueError):
        policy.validate_password(value, True)


def test_flag_only_controls_repetition():
    policy = importlib.import_module("app.passwords")
    policy.validate_password("a" * 8, False)
    policy.validate_password("abcdefghijklmnopqrstuvwxyzABCDEF", True)
    with pytest.raises(ValueError):
        policy.validate_password("a " * 4, False)


@pytest.mark.parametrize("value", ["", "has space", "a" * 65, "a\x00b"])
def test_invalid_login(value):
    policy = importlib.import_module("app.passwords")
    with pytest.raises(ValueError):
        policy.normalize_login(value)


def test_login_normalization():
    policy = importlib.import_module("app.passwords")
    assert policy.normalize_login("ＡＤＭＩＮ")[1] == "admin"
    assert policy.normalize_login("TestMaster")[1] == "testmaster"


def test_password_hash_salt_and_verification():
    policy = importlib.import_module("app.passwords")
    first = policy.hash_password("Synthetic8!")
    second = policy.hash_password("Synthetic8!")
    assert first != second
    assert "Synthetic8!" not in first
    assert policy.verify_password("Synthetic8!", first)
    assert not policy.verify_password("incorrect", first)
    assert not policy.verify_password("", "")
