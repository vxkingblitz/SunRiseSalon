"""Password policy and versioned, bounded scrypt verifiers."""

import hashlib
import hmac
import secrets
import threading
import unicodedata

_slots = threading.BoundedSemaphore(2)


def normalize_login(value: str) -> tuple[str, str]:
    normalized = unicodedata.normalize("NFKC", value)
    if not 1 <= len(normalized) <= 64 or any(
        c.isspace() or unicodedata.category(c).startswith("C") for c in normalized
    ):
        raise ValueError("invalid_login")
    return normalized, normalized.casefold()


def validate_password(value: str, restricted: bool) -> None:
    if not 8 <= len(value) <= 32:
        raise ValueError("password_length")
    if any(c.isspace() for c in value):
        raise ValueError("password_whitespace")
    if restricted and len(set(value)) != len(value):
        raise ValueError("password_repetition")


def _derive(value: str, salt: bytes) -> bytes:
    if not _slots.acquire(blocking=False):
        raise RuntimeError("busy")
    try:
        return hashlib.scrypt(
            value.encode("utf-8"), salt=salt, dklen=32, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024
        )
    finally:
        _slots.release()


def hash_password(value: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt$32768$8$1${salt.hex()}${_derive(value, salt).hex()}"


def valid_hash(encoded: str) -> bool:
    try:
        kind, n, r, p, salt, digest = encoded.split("$")
        return (
            (kind, n, r, p) == ("scrypt", "32768", "8", "1")
            and len(bytes.fromhex(salt)) == 16
            and len(bytes.fromhex(digest)) == 32
        )
    except (ValueError, TypeError):
        return False


def verify_password(value: str, encoded: str) -> bool:
    if not valid_hash(encoded):
        return False
    parts = encoded.split("$")
    return hmac.compare_digest(_derive(value, bytes.fromhex(parts[4])), bytes.fromhex(parts[5]))
