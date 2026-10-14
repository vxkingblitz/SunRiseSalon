import concurrent.futures
import importlib
import sys
import time

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("stage", ["connect", "sql"])
def test_hung_probe_has_deadline_and_live_recovers(monkeypatch, stage):
    monkeypatch.setenv("DB_PASSWORD", "test")
    module = importlib.import_module("app.main")
    db = importlib.import_module("app.db")
    script = """
import time
from unittest.mock import MagicMock
from app import db
engine = MagicMock()
if STAGE == "connect":
    engine.connect.side_effect = lambda: time.sleep(30)
else:
    connection = engine.connect.return_value.__enter__.return_value
    connection.execute.side_effect = lambda *a: time.sleep(30)
db.create_engine = lambda *a, **kw: engine
db.sql_probe()
""".replace("STAGE", repr(stage))
    monkeypatch.setattr(db, "probe_command", lambda: [sys.executable, "-c", script])
    with TestClient(module.app) as client, concurrent.futures.ThreadPoolExecutor(6) as pool:

        def ready():
            start = time.monotonic()
            response = client.get("/health/ready")
            return response.status_code, time.monotonic() - start

        futures = [pool.submit(ready) for _ in range(4)]
        time.sleep(0.15)
        start = time.monotonic()
        assert client.get("/health/live").status_code == 200
        assert time.monotonic() - start <= 1
        assert db.active_probes() <= 2
        results = [future.result(timeout=4) for future in futures]
        assert all(status == 503 and elapsed <= 3.2 for status, elapsed in results)
        assert db.active_probes() == 0
        monkeypatch.setattr(db, "probe_command", lambda: [sys.executable, "-c", "pass"])
        assert client.get("/health/ready").status_code == 200


def test_exhausted_probe_pool_has_same_deadline(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "test")
    db = importlib.import_module("app.db")
    assert db.PROBE_SLOTS.acquire(timeout=0)
    assert db.PROBE_SLOTS.acquire(timeout=0)
    try:
        start = time.monotonic()
        with pytest.raises(TimeoutError):
            db.probe_database()
        assert time.monotonic() - start <= 3.2
    finally:
        db.PROBE_SLOTS.release()
        db.PROBE_SLOTS.release()


def test_configuration_time_is_included_in_pool_deadline(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "test")
    db = importlib.import_module("app.db")
    settings = importlib.import_module("app.settings")
    original = settings.load_settings

    def slow_settings():
        time.sleep(0.35)
        return original()

    monkeypatch.setattr(settings, "load_settings", slow_settings)
    assert db.PROBE_SLOTS.acquire(timeout=0)
    assert db.PROBE_SLOTS.acquire(timeout=0)
    try:
        start = time.monotonic()
        with pytest.raises(TimeoutError):
            db.probe_database()
        assert time.monotonic() - start <= 3.2
    finally:
        db.PROBE_SLOTS.release()
        db.PROBE_SLOTS.release()
