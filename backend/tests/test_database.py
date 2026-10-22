"""Assertions intentionally run against real, preflight-validated PostgreSQL."""
import os
import subprocess
from pathlib import Path

import psycopg
import pytest


def connect(url):
    return psycopg.connect(url.set(drivername="postgresql").render_as_string(hide_password=False), connect_timeout=3)


def test_own_database_and_privileges(database):
    service, url = database
    with connect(url) as connection:
        assert connection.execute("SELECT current_database(), current_user").fetchone() == (service, service + "_app")
        assert connection.execute("SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname=current_user").fetchone() == (False, False, False)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute("CREATE ROLE forbidden_bootstrap_role")
    # PostgreSQL rejects CREATE DATABASE in a transaction before checking rights.
    # Autocommit is required to exercise the intended privilege assertion.
    with connect(url) as connection:
        connection.autocommit = True
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute("CREATE DATABASE forbidden_bootstrap_database")


@pytest.mark.parametrize("target", ["identity", "salon", "postgres", "template1"])
def test_foreign_and_system_connect_denied(database, target):
    service, url = database
    if target == service:
        return
    with pytest.raises(psycopg.OperationalError, match="permission denied for database"):
        connect(url.set(database=target))


def test_migrations_repeat_and_only_own_revision(database):
    service, url = database
    root = Path(__file__).resolve().parents[2] / "backend/services" / service
    env = {k: v for k, v in os.environ.items() if not k.startswith("DB_")}
    env["DATABASE_URL"] = url.render_as_string(hide_password=False)
    for _ in range(2):
        result = subprocess.run([str(root / ".venv/bin/alembic"), "upgrade", "head"], cwd=root, env=env, capture_output=True, timeout=30)
        assert result.returncode == 0, "Service migration failed (output withheld to protect credentials)"
    with connect(url) as connection:
        # New domain migrations extend each independent bootstrap chain.
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (service + "_0002",)


def test_control_data_transaction_rolled_back(database):
    _, url = database
    with connect(url) as connection:
        connection.execute("CREATE TABLE bootstrap_acceptance (id integer PRIMARY KEY, note text)")
        connection.execute("INSERT INTO bootstrap_acceptance VALUES (1, 'bootstrap-control')")
        assert connection.execute("SELECT note FROM bootstrap_acceptance WHERE id=1").fetchone() == ("bootstrap-control",)
        connection.rollback()
