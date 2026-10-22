"""Salted scrypt hashes; no password or opaque session token logging."""

import hashlib
import secrets
import threading

HASH_SLOTS = threading.BoundedSemaphore(2)


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt if salt is not None else secrets.token_bytes(16)
    with HASH_SLOTS:
        digest = hashlib.scrypt(
            password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=256 * 1024 * 1024
        )
    return f"scrypt$131072$8$1${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n, r, p, salt, _digest = encoded.split("$")
        if (scheme, n, r, p) != ("scrypt", "131072", "8", "1"):
            return False
        return secrets.compare_digest(hash_password(password, bytes.fromhex(salt)), encoded)
    except (ValueError, TypeError):
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
