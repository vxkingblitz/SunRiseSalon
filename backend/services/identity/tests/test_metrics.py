import importlib
from unittest.mock import Mock

from fastapi.testclient import TestClient


def test_metrics_contract(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "synthetic-secret-marker")
    runtime = importlib.import_module("app.main")
    monkeypatch.setattr(runtime, "probe_database", Mock(side_effect=RuntimeError()))
    with TestClient(runtime.app, raise_server_exceptions=False) as client:
        before = client.get("/metrics")
        assert before.status_code == 200
        assert "text/plain" in before.headers["content-type"]
        for route in ("live", "ready"):
            client.get(f"/health/{route}")
        assert client.get("/metrics").text == before.text
        for number in range(20):
            assert (
                client.get(f"/missing-{number}?secret=synthetic-secret-marker").status_code == 404
            )
        client.request("CUSTOM", "/missing")
        text = client.get("/metrics").text
        assert 'http_requests_total{method="GET",route="unmatched",status="404"}' in text
        assert 'method="OTHER"' in text
        assert "http_request_duration_seconds_bucket" in text
        assert "synthetic-secret-marker" not in text
        assert "missing-" not in text
        assert "health/" not in text


def test_route_template_and_error(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "synthetic-secret-marker")
    from fastapi import FastAPI

    from app.metrics import install_metrics

    app = FastAPI()
    install_metrics(app)

    @app.get("/items/{item_id}")
    def item(item_id: str):
        return {"id": item_id}

    @app.get("/broken")
    def broken():
        raise RuntimeError("synthetic-secret-marker")

    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/items/123").status_code == 200
        assert client.get("/items/456").status_code == 200
        assert client.get("/broken").status_code == 500
        text = client.get("/metrics").text
        assert 'http_requests_total{method="GET",route="/items/{item_id}",status="200"} 2.0' in text
        assert 'http_requests_total{method="GET",route="/broken",status="500"} 1.0' in text
        assert "synthetic-secret-marker" not in text
