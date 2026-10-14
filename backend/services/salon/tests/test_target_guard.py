import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]


def guard():
    spec = importlib.util.spec_from_file_location("target", ROOT / "scripts/test_target.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"BOOTSTRAP_TEST_ENV": "1"},
        {
            "BOOTSTRAP_TEST_ENV": "1",
            "TEST_COMPOSE_PROJECT": "production",
            "TEST_IDENTITY_DATABASE_URL": "postgresql+psycopg://identity_app:secret@127.0.0.1:5432/identity",
            "TEST_SALON_DATABASE_URL": "postgresql+psycopg://salon_app:secret@127.0.0.1:5432/salon",
        },
    ],
)
def test_missing_or_unsafe_target_rejected_before_docker(env, monkeypatch):
    module = guard()

    def forbidden(*args, **kwargs):
        pytest.fail("Docker must not be queried for an invalid target")

    monkeypatch.setattr(module.subprocess, "run", forbidden)
    with pytest.raises(ValueError):
        module.validate_target(env)


def test_wrong_url_rejected_before_docker(monkeypatch):
    module = guard()
    env = {
        "BOOTSTRAP_TEST_ENV": "1",
        "TEST_COMPOSE_PROJECT": "sunrise-test-guard",
        "TEST_IDENTITY_DATABASE_URL": "postgresql+psycopg://identity_app:marker@remote:5432/identity",
        "TEST_SALON_DATABASE_URL": "postgresql+psycopg://salon_app:marker@127.0.0.1:5432/salon",
    }
    monkeypatch.setattr(module.subprocess, "run", lambda *a, **kw: pytest.fail("unsafe URL"))
    with pytest.raises(ValueError) as error:
        module.validate_target(env)
    assert "marker" not in str(error.value)


@pytest.mark.parametrize("fault", [None, "project", "port", "volume", "health"])
def test_labels_port_volume_and_health(monkeypatch, fault):
    import subprocess

    module = guard()
    project = "sunrise-test-guard"
    env = {"BOOTSTRAP_TEST_ENV": "1", "TEST_COMPOSE_PROJECT": project}
    for service in ("identity", "salon"):
        env[f"TEST_{service.upper()}_DATABASE_URL"] = (
            f"postgresql+psycopg://{service}_app:marker@127.0.0.1:5432/{service}"
        )
    container = {
        "Config": {
            "Labels": {
                "com.docker.compose.project": project,
                "com.docker.compose.service": "postgres",
            }
        },
        "State": {"Health": {"Status": "healthy"}},
        "NetworkSettings": {"Ports": {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "5432"}]}},
        "Mounts": [
            {"Type": "volume", "Destination": "/var/lib/postgresql/data", "Name": "test-volume"}
        ],
    }
    volume = {
        "Labels": {
            "com.docker.compose.project": project,
            "com.docker.compose.volume": "postgres_data",
        }
    }
    if fault == "project":
        container["Config"]["Labels"]["com.docker.compose.project"] = "production"
    elif fault == "port":
        container["NetworkSettings"]["Ports"]["5432/tcp"][0]["HostIp"] = "0.0.0.0"
    elif fault == "volume":
        volume["Labels"]["com.docker.compose.project"] = "production"
    elif fault == "health":
        container["State"]["Health"]["Status"] = "starting"
    monkeypatch.setattr(
        module.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess([], 0, "test-id\n")
    )
    monkeypatch.setattr(
        module, "docker_json", lambda *args: [volume if args[0] == "volume" else container]
    )
    if fault:
        with pytest.raises(ValueError):
            module.validate_target(env)
    else:
        assert set(module.validate_target(env)) == {"identity", "salon"}
