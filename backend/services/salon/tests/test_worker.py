import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest


def test_worker_settings_without_database(monkeypatch):
    monkeypatch.setenv("CELERY_BROKER_URL", "redis://127.0.0.1:6379/0")
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    module = importlib.import_module("app.worker")
    app = module.celery_app
    assert app.conf.broker_url == "redis://127.0.0.1:6379/0"
    assert app.conf.result_backend is None
    assert app.conf.task_default_queue == "salon"
    assert app.conf.accept_content == ["json"]
    assert app.conf.task_serializer == "json"
    assert app.conf.enable_utc is True
    assert app.conf.broker_connection_max_retries == 10
    assert not app.conf.beat_schedule
    assert all(name.startswith("celery.") for name in app.tasks)


@pytest.mark.parametrize(
    "url", ["https://marker@host/x", "redis://marker@host:bad/0", "redis://host/-1"]
)
def test_invalid_broker_is_safe(url):
    result = subprocess.run(
        [sys.executable, "-c", "import app.worker"],
        cwd=Path(__file__).resolve().parents[1],
        env=os.environ | {"CELERY_BROKER_URL": url},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode != 0
    assert "broker configuration" in result.stderr.lower()
    assert "marker" not in result.stderr + result.stdout
