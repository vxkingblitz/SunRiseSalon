import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]


@pytest.mark.parametrize("script", ["smoke-local.sh", "smoke-prod.sh"])
@pytest.mark.parametrize("args", [[], ["--project", ""], ["--project", "unsafe/path"]])
def test_local_smoke_requires_explicit_project(args, script):
    result = subprocess.run(
        ["bash", str(ROOT / "scripts" / script), *args], capture_output=True, text=True, timeout=10
    )
    assert result.returncode != 0
    assert "--project" in result.stderr
