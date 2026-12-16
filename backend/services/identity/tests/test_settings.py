import importlib

import pytest


@pytest.fixture
def config(monkeypatch, tmp_path):
    for key in tuple(__import__("os").environ):
        if key.startswith("DB_") or key in {
            "DATABASE_URL",
            "IDENTITY_DB_PASSWORD",
            "SALON_DB_PASSWORD",
        }:
            monkeypatch.delenv(key)
    module = importlib.import_module("app.settings")
    env = tmp_path / ".env"
    monkeypatch.setattr(module, "ENV_FILE", env)
    return module, env


def test_password_required_and_safe(config):
    module, _ = config
    with pytest.raises(ValueError, match="DB_PASSWORD"):
        module.load_settings()


def test_file_password_raw_and_own_database(config):
    module, env = config
    secret = "marker@/%#$"
    env.write_text(f"IDENTITY_DB_PASSWORD='{secret}'\nSALON_DB_PASSWORD='other'\n")
    settings = module.load_settings()
    assert settings.database_url.password == secret
    assert settings.database_url.database == "identity"
    assert settings.database_url.username == "identity_app"
    assert secret not in repr(settings)


def test_process_environment_overrides_file(config, monkeypatch):
    module, env = config
    env.write_text("IDENTITY_DB_PASSWORD='file'\nDB_HOST=file-host\n")
    monkeypatch.setenv("DB_PASSWORD", "process")
    monkeypatch.setenv("DB_HOST", "process-host")
    settings = module.load_settings()
    assert settings.database_url.password == "process"
    assert settings.database_url.host == "process-host"


def test_url_override_replaces_file(config, monkeypatch):
    module, env = config
    env.write_text("IDENTITY_DB_PASSWORD='file'\nDB_HOST=file-host\n")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:secret@override:5432/db")
    assert module.load_settings().database_url.host == "override"
    monkeypatch.setenv("DB_HOST", "ambiguous")
    with pytest.raises(ValueError, match="DATABASE_URL"):
        module.load_settings()


@pytest.mark.parametrize(
    "url",
    [
        "mysql://u:password-marker@db/x",
        "postgresql+psycopg://u:password-marker@db:bad/x",
        "postgresql+psycopg://db/x",
        "not-a-url-password-marker",
    ],
)
def test_invalid_url_is_safe(config, monkeypatch, url, caplog):
    module, _ = config
    monkeypatch.setenv("DATABASE_URL", url)
    with pytest.raises(ValueError) as error:
        module.load_settings()
    assert "password-marker" not in str(error.value) + caplog.text


@pytest.mark.parametrize("port", ["0", "65536", "invalid"])
def test_invalid_port(config, monkeypatch, port):
    module, _ = config
    monkeypatch.setenv("DB_PASSWORD", "test")
    monkeypatch.setenv("DB_PORT", port)
    with pytest.raises(ValueError):
        module.load_settings()


def test_auth_settings(config, monkeypatch, tmp_path):
    module, env = config
    path = tmp_path / "accounts.enc"
    env.write_text(f"ACCOUNTS_FILE={path}\nAUTH_ALLOWED_ORIGINS=https://localhost:8443\nAUTH_COOKIE_SECURE=true\n")
    auth = module.load_auth_settings()
    assert auth.accounts_file == path
    assert auth.allowed_origins == frozenset({"https://localhost:8443"})
    assert auth.cookie_secure is True


@pytest.mark.parametrize("origin", ["*", "https://example.test/path", "null", "file://local", "https://u:secret-marker@example.test"])
def test_invalid_auth_origin_is_safe(config, monkeypatch, origin):
    module, _ = config
    monkeypatch.setenv("AUTH_ALLOWED_ORIGINS", origin)
    with pytest.raises(ValueError) as error:
        module.load_auth_settings()
    assert "secret-marker" not in str(error.value)
