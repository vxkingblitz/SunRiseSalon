"""Never load ordinary .env or connect before the test-target preflight."""
import importlib.util
import os
from pathlib import Path

import pytest


def pytest_sessionstart(session):
    path = Path(__file__).resolve().parents[2] / "scripts/test_target.py"
    spec = importlib.util.spec_from_file_location("test_target", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        session.config.test_urls = module.validate_target(os.environ)
    except ValueError as error:
        raise pytest.UsageError(str(error)) from None


@pytest.fixture(params=["identity", "salon"])
def database(request):
    return request.param, request.config.test_urls[request.param]
