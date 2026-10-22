"""Read-only local probes. No start/stop, migrations or writes."""
import json
import socket
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from sqlalchemy import URL

from test_target import docker_json, validate_target

ROOT = Path(__file__).resolve().parents[1]


def main():
    # Hard wall-clock bound, including Docker CLI and broker round trips.
    watchdog = threading.Timer(119, lambda: __import__("os")._exit(1))
    watchdog.daemon = True
    watchdog.start()
    project = sys.argv[1]
    config = dotenv_values(ROOT / ".env")
    env = {"TEST_COMPOSE_PROJECT": project}
    for service in ("identity", "salon"):
        password = (__import__("os").environ.get("DB_PASSWORD")
                    or __import__("os").environ.get(service.upper() + "_DB_PASSWORD")
                    or config.get(service.upper() + "_DB_PASSWORD"))
        env[f"TEST_{service.upper()}_DATABASE_URL"] = URL.create(
            "postgresql+psycopg", username=service + "_app", password=password,
            host="127.0.0.1", port=5432, database=service,
        ).render_as_string(hide_password=False)
    urls = validate_target(env, require_test=False)
    result = subprocess.run(["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={project}",
                             "--filter", "label=com.docker.compose.service=redis"],
                            check=True, capture_output=True, text=True, timeout=10)
    redis = docker_json("inspect", result.stdout.strip())[0]
    assert redis["Config"]["Labels"]["com.docker.compose.project"] == project
    assert redis["State"]["Health"]["Status"] == "healthy"
    assert redis["NetworkSettings"]["Ports"]["6379/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "6379"}]
    for service, url in urls.items():
        dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
        with psycopg.connect(dsn, connect_timeout=3) as connection:
            assert connection.execute("SELECT current_database(),current_user").fetchone() == (service, service + "_app")
            assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (service + "_0002",)
        for foreign in ({"identity", "salon", "postgres", "template1"} - {service}):
            try:
                psycopg.connect(url.set(drivername="postgresql", database=foreign).render_as_string(hide_password=False), connect_timeout=3)
            except psycopg.OperationalError as error:
                assert "permission denied for database" in str(error)
            else:
                raise AssertionError("Foreign database connection allowed")
        port = 8001 if service == "identity" else 8002
        for origin in (f"http://127.0.0.1:{port}", f"http://127.0.0.1:5173/api/{service}"):
            for route, status in (("live", "alive"), ("ready", "ready")):
                with urllib.request.urlopen(f"{origin}/health/{route}", timeout=4) as response:
                    assert json.load(response) == {"service": service, "status": status}
    for path, marker in (("/", b'@vite/client'), ("/src/main.js", b'createApp')):
        with urllib.request.urlopen("http://127.0.0.1:5173" + path, timeout=4) as response:
            assert marker in response.read()
    sys.path.insert(0, str(ROOT / "backend/services/salon"))
    from app.worker import celery_app
    assert celery_app.conf.broker_url == "redis://127.0.0.1:6379/0"
    destination = "salon@" + socket.gethostname()
    inspect = celery_app.control.inspect(destination=[destination], timeout=10)
    assert inspect.ping() == {destination: {"ok": "pong"}}
    assert [q["name"] for q in inspect.active_queues()[destination]] == ["salon"]
    print(f"PASS smoke-local | project={project} | database, HTTP, Vite, worker={destination}")
    watchdog.cancel()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("FAIL smoke-local: target or running component did not satisfy the contract (credentials withheld)", file=sys.stderr)
        sys.exit(1)
