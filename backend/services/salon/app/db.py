"""Bounded synchronous SQL probes in disposable child processes.

The parent owns the deadline and reaps timed-out children. No credentials are
passed in argv, no exception/DSN from the child is exposed or logged.
"""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from sqlalchemy import URL, create_engine, text

DEADLINE_SECONDS = 3.0
PROBE_SLOTS = threading.BoundedSemaphore(2)
_count_lock = threading.Lock()
_active = 0


def active_probes() -> int:
    with _count_lock:
        return _active


def probe_command() -> list[str]:
    return [sys.executable, "-m", "app.db"]


def probe_database() -> None:
    global _active
    from app.settings import load_settings

    deadline = time.monotonic() + DEADLINE_SECONDS
    url = load_settings().database_url
    payload = json.dumps(
        {
            key: getattr(url, key)
            for key in ("drivername", "username", "password", "host", "port", "database")
        }
    )
    if not PROBE_SLOTS.acquire(timeout=max(0.0, deadline - time.monotonic())):
        raise TimeoutError("Database probe capacity timeout")
    with _count_lock:
        _active += 1
    try:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Database probe deadline")
        # subprocess.run kills and waits for the child on timeout. Its socket is
        # closed by the OS, including during libpq connect or blocked SQL reads.
        result = subprocess.run(
            probe_command(),
            timeout=remaining,
            check=False,
            cwd=Path(__file__).resolve().parents[1],
            input=payload,
            text=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if result.returncode != 0:
            raise RuntimeError("Database unavailable")
    finally:
        with _count_lock:
            _active -= 1
        PROBE_SLOTS.release()


def sql_probe(url: URL | None = None) -> None:
    if url is None:
        from app.settings import load_settings

        url = load_settings().database_url
    engine = create_engine(
        url,
        pool_size=1,
        max_overflow=0,
        pool_timeout=3,
        connect_args={"connect_timeout": 3, "options": "-c statement_timeout=3000 -c timezone=UTC"},
    )
    try:
        with engine.connect() as connection:
            if connection.execute(text("SELECT 1")).scalar_one() != 1:
                raise RuntimeError("Database probe failed")
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        sql_probe(URL.create(**json.load(sys.stdin)))
    except Exception:
        sys.exit(1)
