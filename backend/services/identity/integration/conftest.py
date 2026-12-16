"""Opt-in real PostgreSQL tests, excluded from ordinary discovery."""

import importlib.util
import os
from pathlib import Path
from uuid import uuid4

import pytest


def pytest_sessionstart(session):
    script = Path(__file__).resolve().parents[4] / "scripts/test_target.py"
    spec = importlib.util.spec_from_file_location("identity_test_target", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        session.config.test_urls = module.validate_target(os.environ)
    except ValueError as error:
        raise pytest.UsageError(str(error)) from None


@pytest.fixture
def database_url(request):
    return request.config.test_urls["identity"]


@pytest.fixture
def scenario_url(database_url):
    """Keep each scenario's data in a new schema; never delete test data."""
    from sqlalchemy import create_engine, text

    from app.models import Base

    schema = "acceptance_" + uuid4().hex
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    finally:
        engine.dispose()
    url = database_url.set(query={"options": f"-csearch_path={schema}"})
    engine = create_engine(url)
    try:
        Base.metadata.create_all(engine)
    finally:
        engine.dispose()
    return url
