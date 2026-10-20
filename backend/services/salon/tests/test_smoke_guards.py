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


def test_production_smoke_rejects_internal_port_publication(tmp_path):
    # An API with a host port is never a valid production target.
    fake = tmp_path / "docker"
    fake.write_text("""#!/bin/bash
case "$1" in
  compose) echo container-id ;;
  inspect)
    case "$3" in
      *Labels*) echo sunrise-test-guard/postgres ;;
      *State*) echo running/healthy ;;
    esac ;;
  port) echo '5432/tcp -> 127.0.0.1:5432' ;;
esac
""")
    fake.chmod(0o755)
    import os

    result = subprocess.run(
        ["bash", str(ROOT / "scripts/smoke-prod.sh"), "--project", "sunrise-test-guard"],
        capture_output=True,
        text=True,
        timeout=10,
        env={**os.environ, "PATH": str(tmp_path) + ":" + os.environ["PATH"]},
    )
    assert result.returncode != 0
    assert "exposes an internal port" in result.stderr


def test_production_smoke_keeps_unterminated_docker_output(tmp_path):
    # OpenSSL -A and encoded credentials intentionally have no final newline.
    fake = tmp_path / "docker"
    fake.write_text("#!/bin/bash\nprintf 'public-certificate-base64'")
    fake.chmod(0o755)
    source = (ROOT / "scripts/smoke-prod.sh").read_text().split("compose=(-p")[0]
    source += "docker_bounded '' public-certificate\n"
    import os

    helper = tmp_path / "bounded.sh"
    helper.write_text(source)
    result = subprocess.run(
        ["bash", str(helper), "--project", "sunrise-test-guard"],
        capture_output=True,
        text=True,
        timeout=10,
        env={**os.environ, "PATH": str(tmp_path) + ":" + os.environ["PATH"]},
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "public-certificate-base64"
