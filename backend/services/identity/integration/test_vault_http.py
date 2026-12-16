from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.accounts import AccountStore
from app.http_security import BrowserSecurity
from app.vault_api import install_vault_api

PREFIX = "/api/identity"
ORIGIN = "http://testserver"


def test_vault_http_origin_csrf_and_safe_validation(scenario_url, tmp_path):
    store = AccountStore(scenario_url, tmp_path / "accounts.enc")
    store.start()
    app = FastAPI()
    install_vault_api(app, store, BrowserSecurity(frozenset({ORIGIN}), False))
    outer = FastAPI()
    outer.mount(PREFIX, app)
    try:
        with TestClient(outer) as client:
            assert client.get(PREFIX + "/vault/status").json()["state"] == "initialize_required"
            body = {"phrase": "Synthetic phrase", "confirmation": "Synthetic phrase"}
            assert client.post(PREFIX + "/vault/initialize", json=body).status_code == 403
            csrf = client.get(PREFIX + "/auth/context").json()["csrf_token"]
            headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}
            assert (
                client.post(
                    PREFIX + "/vault/initialize",
                    json=body,
                    headers={**headers, "Origin": "https://evil.invalid"},
                ).status_code
                == 403
            )
            response = client.post(
                PREFIX + "/vault/initialize",
                json={"phrase": ["secret-marker"], "confirmation": "secret-marker"},
                headers=headers,
            )
            assert response.status_code == 422 and "secret-marker" not in response.text
            assert (
                client.post(PREFIX + "/vault/initialize", json=body, headers=headers).status_code
                == 204
            )
            assert client.get(PREFIX + "/vault/status").json()["state"] == "unlocked"
    finally:
        store.stop()
