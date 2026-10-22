import importlib
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

ORIGIN = "http://127.0.0.1:5173"
PASSWORD = "Synthetic-password-123"
NEW_PASSWORD = "Synthetic-new-password-456"


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "test-password-marker")
    return importlib.import_module("app.main")


def test_authentication_contract_exists(runtime):
    with TestClient(runtime.app) as client:
        assert client.get("/auth/me").status_code == 401
        assert client.get("/users").status_code == 401


@lru_cache
def password_hash():
    from app.security import hash_password

    return hash_password(PASSWORD)


@pytest.fixture
def employees(runtime, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    from app.database import get_db
    from app.models import Base, Employee

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for role in ("owner", "admin", "master"):
            db.add(
                Employee(
                    login=role,
                    display_name=f"Test {role}",
                    role=role,
                    password_hash=password_hash(),
                )
            )
        db.commit()

    def override():
        with Session(engine) as db:
            yield db

    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")
    monkeypatch.setenv("IDENTITY_SERVICE_TOKEN", "synthetic-service-key-at-least-32-chars")
    runtime.app.dependency_overrides[get_db] = override
    with TestClient(
        runtime.app,
        base_url="http://testserver/api/identity/",
        root_path="/api/identity",
        headers={"Origin": ORIGIN},
    ) as client:
        yield client, engine
    runtime.app.dependency_overrides.clear()
    engine.dispose()


def login(client, role="owner", password=PASSWORD):
    response = client.post("auth/login", json={"login": role, "password": password})
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    return response


def test_login_cookie_profile_and_logout(employees):
    client, _ = employees
    response = login(client)
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Max-Age=43200" in cookie
    assert response.headers["cache-control"] == "no-store"
    profile = client.get("auth/me").json()
    assert profile["user"]["role"] == "owner"
    assert "password" not in str(profile)
    token = client.cookies.get("sunrise_session")
    assert client.post("auth/logout").status_code == 204
    assert client.get("auth/me", headers={"Cookie": f"sunrise_session={token}"}).status_code == 401


@pytest.mark.parametrize("role", ["owner", "admin", "master"])
def test_role_matrix_and_safe_directory(employees, role):
    client, _ = employees
    login(client, role)
    response = client.get("users?limit=2&offset=0")
    assert response.status_code == (403 if role == "master" else 200)
    if role != "master":
        assert response.json()["total"] == 3
        assert len(response.json()["items"]) == 2
        assert set(response.json()["items"][0]) == {"id", "login", "display_name", "role", "active"}
    created = client.post(
        "users",
        json={
            "login": "New.Master",
            "display_name": "Test employee",
            "role": "master",
            "password": PASSWORD,
        },
    )
    assert created.status_code == (201 if role == "owner" else 403)
    if role == "owner":
        assert (
            client.post(
                "users",
                json={
                    "login": "new.master",
                    "display_name": "Duplicate",
                    "role": "master",
                    "password": PASSWORD,
                },
            ).status_code
            == 409
        )
        login(client, "new.master")


def test_login_errors_expiry_csrf_and_secret_validation(employees):
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.models import LoginSession

    client, engine = employees
    for name, password in (("missing", PASSWORD), ("owner", "wrong")):
        response = client.post("auth/login", json={"login": name, "password": password})
        assert response.status_code == 401
        assert response.json() == {"detail": "Неверный логин или пароль"}
    login(client)
    assert client.post("auth/logout", headers={"Origin": "https://evil.invalid"}).status_code == 403
    assert client.post("auth/logout", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    response = client.post(
        "users",
        json={"login": "bad", "display_name": "Test", "role": "owner", "password": "secret-marker"},
    )
    assert response.status_code == 422
    assert "secret-marker" not in response.text
    with Session(engine) as db:
        session = db.scalars(select(LoginSession)).one()
        session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    assert client.get("auth/me").status_code == 401


def test_password_change_and_owner_reset_revoke_sessions(employees):
    client, _ = employees
    login(client, "master")
    master_id = client.get("auth/me").json()["user"]["id"]
    old_cookie = client.cookies.get("sunrise_session")
    assert (
        client.post(
            "auth/password", json={"current_password": "wrong", "password": NEW_PASSWORD}
        ).status_code
        == 401
    )
    assert (
        client.post(f"users/{master_id}/password", json={"password": NEW_PASSWORD}).status_code
        == 403
    )
    assert (
        client.post(
            "auth/password", json={"current_password": PASSWORD, "password": NEW_PASSWORD}
        ).status_code
        == 204
    )
    assert client.get("auth/me").status_code == 401
    login(client, "master", NEW_PASSWORD)
    changed_cookie = client.cookies.get("sunrise_session")
    login(client, "owner")
    assert (
        client.post(f"users/{master_id}/password", json={"password": PASSWORD}).status_code == 204
    )
    assert (
        client.get("auth/me", headers={"Cookie": f"sunrise_session={old_cookie}"}).status_code
        == 401
    )
    assert (
        client.get("auth/me", headers={"Cookie": f"sunrise_session={changed_cookie}"}).status_code
        == 401
    )
    login(client, "master")


def test_introspection_requires_service_key_and_active_session(employees):
    client, _ = employees
    login(client, "master")
    response = client.post("internal/auth/introspect")
    assert response.status_code == 403
    headers = {"X-Service-Token": "synthetic-service-key-at-least-32-chars"}
    response = client.post("internal/auth/introspect", headers=headers)
    assert response.status_code == 200
    assert set(response.json()) == {"id", "login", "display_name", "role"}
    client.post("auth/logout")
    assert client.post("internal/auth/introspect", headers=headers).status_code == 401


def test_cli_bootstrap_idempotence_and_recovery(employees, monkeypatch):
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app import cli
    from app.models import Employee
    from app.security import verify_password

    _, engine = employees
    prompt = Mock(return_value=NEW_PASSWORD)
    monkeypatch.setattr(cli.getpass, "getpass", prompt)
    with Session(engine) as db:
        before = db.scalars(select(Employee).where(Employee.role == "owner")).one()
        original = before.password_hash
        assert cli.create_owner(db, "replacement", "Replacement") is False
        assert before.password_hash == original
        assert prompt.call_count == 0
        assert cli.recover_owner(db) is True
        assert verify_password(NEW_PASSWORD, before.password_hash)


def test_hashes_are_salted_and_password_is_not_trimmed():
    from app.security import hash_password, verify_password

    first, second = hash_password(PASSWORD), hash_password(PASSWORD)
    assert first != second and PASSWORD not in first
    assert verify_password(PASSWORD, first)
    assert not verify_password(f" {PASSWORD}", first)


def test_cli_creates_first_owner_with_hidden_prompt(employees, monkeypatch):
    from sqlalchemy import delete, select
    from sqlalchemy.orm import Session

    from app import cli
    from app.models import Employee

    _, engine = employees
    monkeypatch.setattr(cli.getpass, "getpass", Mock(return_value=PASSWORD))
    with Session(engine) as db:
        db.execute(delete(Employee))
        db.commit()
        assert cli.create_owner(db, "First.Owner", "Test Owner") is True
        owner = db.scalars(select(Employee)).one()
        assert owner.role == "owner" and owner.login == "first.owner"
        assert PASSWORD not in owner.password_hash
