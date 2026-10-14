import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture
def harness(tmp_path):
    root = tmp_path / "project"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts/check.sh", root / "scripts/check.sh")
    binaries = tmp_path / "bin"
    binaries.mkdir()
    for tool in ("dirname", "bash"):
        (binaries / tool).symlink_to(shutil.which(tool))
    for tool in ("uv", "npm"):
        path = binaries / tool
        path.write_text(
            "#!/bin/bash\n"
            'printf "%s %s\\n" "${PWD}" "$*" >> "$CHECK_LOG"\n'
            'if [[ "$*" == *"$FAIL_COMMAND"* && -n "$FAIL_COMMAND" ]]; then exit 7; fi\n'
            '[[ "${UV_NO_SYNC:-}" == 1 ]]\n'
        )
        path.chmod(0o755)
    for service in ("identity", "salon"):
        path = root / "backend/services" / service / ".venv/bin"
        path.mkdir(parents=True)
        (path / "python").symlink_to(shutil.which("python3"))
    (root / "frontend/node_modules").mkdir(parents=True)
    env = os.environ | {
        "PATH": str(binaries),
        "CHECK_LOG": str(tmp_path / "commands"),
        "FAIL_COMMAND": "",
    }
    return root, binaries, env


def test_success_from_other_directory(harness, tmp_path):
    root, _, env = harness
    result = subprocess.run(
        ["/bin/bash", str(root / "scripts/check.sh")],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0
    assert result.stdout.count("PASS |") == 11
    assert len(Path(env["CHECK_LOG"]).read_text().splitlines()) == 11


def test_failure_keeps_independent_checks(harness):
    root, _, env = harness
    result = subprocess.run(
        ["/bin/bash", str(root / "scripts/check.sh")],
        env=env | {"FAIL_COMMAND": "pytest"},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode != 0
    assert result.stdout.count("FAIL |") == 2
    assert "npm run build" in result.stdout


def test_missing_uv_still_runs_frontend(harness):
    root, binaries, env = harness
    (binaries / "uv").unlink()
    result = subprocess.run(
        ["/bin/bash", str(root / "scripts/check.sh")],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode != 0
    assert "NOT RUN |" in result.stdout
    assert "npm run build" in result.stdout
