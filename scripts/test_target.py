"""Read-only preflight for explicitly opted-in local integration environments."""

import json
import re
import subprocess

from sqlalchemy import make_url


def docker_json(*args):
    result = subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True, timeout=10
    )
    return json.loads(result.stdout)


def validate_target(env, *, require_test=True):
    project = env.get("TEST_COMPOSE_PROJECT", "")
    if (require_test and (env.get("BOOTSTRAP_TEST_ENV") != "1"
                         or not project.startswith("sunrise-test-"))) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", project):
        raise ValueError("Explicit BOOTSTRAP_TEST_ENV=1 and TEST_COMPOSE_PROJECT=sunrise-test-* required")
    urls = {}
    try:
        for service in ("identity", "salon"):
            url = make_url(env[f"TEST_{service.upper()}_DATABASE_URL"])
            if (url.drivername != "postgresql+psycopg" or url.host != "127.0.0.1"
                    or not url.port or url.database != service
                    or url.username != service + "_app" or not url.password or url.query):
                raise ValueError
            urls[service] = url
        if urls["identity"].port != urls["salon"].port:
            raise ValueError
    except Exception:
        raise ValueError("Both TEST_*_DATABASE_URL must identify the selected loopback test database") from None
    try:
        result = subprocess.run(
            ["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={project}",
             "--filter", "label=com.docker.compose.service=postgres"],
            check=True, capture_output=True, text=True, timeout=10,
        )
        ids = result.stdout.split()
        if len(ids) != 1:
            raise ValueError
        container = docker_json("inspect", ids[0])[0]
        labels = container["Config"]["Labels"]
        if labels.get("com.docker.compose.project") != project:
            raise ValueError
        if labels.get("com.docker.compose.service") != "postgres":
            raise ValueError
        if container["State"]["Health"]["Status"] != "healthy":
            raise ValueError
        bindings = container["NetworkSettings"]["Ports"]["5432/tcp"]
        if bindings != [{"HostIp": "127.0.0.1", "HostPort": str(urls["identity"].port)}]:
            raise ValueError
        volumes = [m for m in container["Mounts"] if m["Type"] == "volume"
                   and m["Destination"] == "/var/lib/postgresql/data"]
        if len(volumes) != 1:
            raise ValueError
        volume = docker_json("volume", "inspect", volumes[0]["Name"])[0]
        if volume["Labels"].get("com.docker.compose.project") != project:
            raise ValueError
        if volume["Labels"].get("com.docker.compose.volume") != "postgres_data":
            raise ValueError
    except Exception:
        raise ValueError("Test target labels, health, volume or published port do not match") from None
    return urls
