import importlib
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "test-password-marker")
    module = importlib.import_module("app.main")
    return module


@pytest.mark.parametrize("route,status", [("live", "alive"), ("ready", "ready")])
def test_health_success(runtime, monkeypatch, route, status):
    probe = Mock()
    monkeypatch.setattr(runtime, "probe_database", probe)
    with TestClient(runtime.app) as client:
        response = client.get(f"/health/{route}")
    assert response.status_code == 200
    assert response.json() == {"service": "identity", "status": status}
    assert probe.call_count == (route == "ready")


@pytest.mark.parametrize("error", [RuntimeError("test-password-marker"), TimeoutError()])
def test_ready_failure_is_safe(runtime, monkeypatch, caplog, error):
    monkeypatch.setattr(runtime, "probe_database", Mock(side_effect=error))
    with TestClient(runtime.app) as client:
        response = client.get("/health/ready")
        assert client.get("/health/live").status_code == 200
    assert response.status_code == 503
    assert response.json() == {"service": "identity", "status": "not_ready"}
    assert "test-password-marker" not in response.text + caplog.text


def test_technical_surface_and_redis_independence(runtime, monkeypatch):
    monkeypatch.setenv("CELERY_BROKER_URL", "redis://unreachable.invalid:6379/0")
    monkeypatch.setattr(runtime, "probe_database", Mock())
    with TestClient(runtime.app) as client:
        assert client.get("/health/ready").status_code == 200
        # New employee contracts coexist with technical readiness independently of Redis.
        assert {"/health/live", "/health/ready", "/auth/login", "/users"} <= set(
            client.get("/openapi.json").json()["paths"]
        )
        assert client.get("/clients").status_code == 404
