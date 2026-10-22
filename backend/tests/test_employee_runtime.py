"""Opt-in HTTPS acceptance on the already guarded disposable Compose target."""

import os
import ssl
import subprocess
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import psycopg
import pytest


@pytest.fixture(scope="module")
def runtime():
    base = os.environ.get("TEST_HTTPS_BASE_URL")
    if not base:
        pytest.skip(
            "Set TEST_HTTPS_BASE_URL, TEST_TLS_CA, TEST_OWNER_LOGIN/PASSWORD for HTTPS acceptance"
        )
    context = ssl.create_default_context(cafile=os.environ["TEST_TLS_CA"])
    password = "Synthetic-runtime-password-123"
    with httpx.Client(
        base_url=base, verify=context, headers={"Origin": base}, timeout=8
    ) as client:
        response = client.post(
            "/api/identity/auth/login",
            json={
                "login": os.environ["TEST_OWNER_LOGIN"],
                "password": os.environ["TEST_OWNER_PASSWORD"],
            },
        )
        assert response.status_code == 200
        cookie = response.headers["set-cookie"].lower()
        assert (
            "secure" in cookie and "httponly" in cookie and "samesite=strict" in cookie
        )
        client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        created = []
        for role in ("master", "master", "admin"):
            login = "synthetic." + uuid4().hex[:16]
            response = client.post(
                "/api/identity/users",
                json={
                    "login": login,
                    "display_name": "Synthetic Employee",
                    "role": role,
                    "password": password,
                },
            )
            assert response.status_code == 201
            created.append(response.json())
        yield {
            "base": base,
            "context": context,
            "owner": client,
            "users": created,
            "password": password,
        }


@contextmanager
def employee_client(runtime, user):
    client = httpx.Client(
        base_url=runtime["base"],
        verify=runtime["context"],
        headers={"Origin": runtime["base"]},
        timeout=8,
    )
    response = client.post(
        "/api/identity/auth/login",
        json={"login": user["login"], "password": runtime["password"]},
    )
    assert response.status_code == 200
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    try:
        yield client
    finally:
        client.close()


def test_https_roles_real_identity_and_revocation(runtime, request):
    first, second, admin_user = runtime["users"]
    owner = runtime["owner"]
    assert owner.get("/api/identity/users").status_code == 200
    url = request.config.test_urls["salon"]
    starts = datetime(2026, 10, 22, 9, tzinfo=UTC)
    ids = []
    with psycopg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False)
    ) as db:
        for user in (first, second):
            master = db.execute(
                "INSERT INTO master_refs (identity_id) VALUES (%s) RETURNING id",
                (user["id"],),
            ).fetchone()[0]
            appointment = uuid4()
            db.execute(
                "INSERT INTO appointments VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    appointment,
                    master,
                    "Synthetic Client",
                    "Synthetic Service",
                    starts,
                    starts + timedelta(hours=1),
                ),
            )
            ids.append(str(appointment))
    with employee_client(runtime, first) as master:
        response = master.get(
            "/api/salon/appointments?date=2026-10-22&master_id=" + second["id"],
            headers={"X-Role": "owner", "X-User-Id": second["id"]},
        )
        assert response.status_code == 200
        assert response.json()["total"] == 1
        assert response.json()["items"][0]["id"] == ids[0]
        assert master.get("/api/salon/appointments/" + ids[1]).status_code == 404
        assert master.get("/api/identity/users").status_code == 403
        assert (
            master.post(
                "/api/identity/users",
                json={
                    "login": "forbidden.test",
                    "display_name": "Synthetic",
                    "role": "admin",
                    "password": runtime["password"],
                },
            ).status_code
            == 403
        )
        assert (
            master.post(
                "/api/identity/auth/password",
                json={
                    "current_password": runtime["password"],
                    "password": "Synthetic-changed-password-456",
                },
            ).status_code
            == 204
        )
        assert master.get("/api/salon/appointments").status_code == 401
        login = master.post(
            "/api/identity/auth/login",
            json={
                "login": first["login"],
                "password": "Synthetic-changed-password-456",
            },
        )
        assert login.status_code == 200
        assert (
            owner.post(
                f"/api/identity/users/{first['id']}/password",
                json={"password": runtime["password"]},
            ).status_code
            == 204
        )
        assert master.get("/api/salon/appointments").status_code == 401
    with employee_client(runtime, admin_user) as admin:
        assert admin.get("/api/identity/users").status_code == 200
        assert (
            admin.post(
                "/api/identity/users",
                json={
                    "login": "forbidden.admin",
                    "display_name": "Synthetic",
                    "role": "master",
                    "password": runtime["password"],
                },
            ).status_code
            == 403
        )
    assert owner.post("/api/identity/internal/auth/introspect").status_code == 404


def test_identity_outage_and_recovery(runtime):
    project = os.environ["TEST_COMPOSE_PROJECT"]
    result = subprocess.run(
        [
            "docker",
            "ps",
            "-q",
            "--filter",
            f"label=com.docker.compose.project={project}",
            "--filter",
            "label=com.docker.compose.service=identity",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    containers = result.stdout.split()
    assert len(containers) == 1
    container = containers[0]
    with employee_client(runtime, runtime["users"][1]) as master:
        try:
            subprocess.run(
                ["docker", "stop", container],
                capture_output=True,
                check=True,
                timeout=30,
            )
            assert master.get("/api/salon/appointments").status_code == 503
        finally:
            subprocess.run(
                ["docker", "start", container],
                capture_output=True,
                check=True,
                timeout=30,
            )
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                try:
                    if master.get("/api/identity/health/ready").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
        assert master.get("/api/salon/appointments").status_code == 200
