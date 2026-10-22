"""Seed acceptance uses only the preflight-validated disposable test databases."""

import importlib.util
from pathlib import Path

import psycopg


def snapshot(url, sql):
    with psycopg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False)
    ) as db:
        return db.execute(sql).fetchall()


def test_demo_seed_is_repeatable_and_dry_run_does_not_write(request, monkeypatch):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "seed_demo", root / "scripts/seed_demo.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    urls = request.config.test_urls
    monkeypatch.setattr(module, "target_urls", lambda project: urls)
    monkeypatch.setattr(
        module.getpass, "getpass", lambda prompt: "Synthetic-seed-password-123"
    )
    args = ["--project", "sunrise-test-seed", "--date", "2099-04-15"]
    employees = "SELECT id, login, password_hash FROM employees ORDER BY login"
    appointments = (
        "SELECT id, master_ref, starts_at, ends_at FROM appointments ORDER BY id"
    )
    before = [
        snapshot(urls["identity"], employees),
        snapshot(urls["salon"], appointments),
    ]
    assert module.main(args + ["--dry-run"]) == 0
    assert before == [
        snapshot(urls["identity"], employees),
        snapshot(urls["salon"], appointments),
    ]
    assert module.main(args) == 0
    first = [
        snapshot(urls["identity"], employees),
        snapshot(urls["salon"], appointments),
    ]
    assert {row[1] for row in first[0]} >= {
        "demo.admin",
        "demo.master1",
        "demo.master2",
        "demo.master3",
    }
    assert (
        len(
            snapshot(
                urls["salon"],
                "SELECT id FROM appointments WHERE starts_at >= '2099-04-15' AND starts_at < '2099-04-20'",
            )
        )
        == 45
    )
    assert module.main(args) == 0
    assert first == [
        snapshot(urls["identity"], employees),
        snapshot(urls["salon"], appointments),
    ]
    assert module.main(args + ["--dry-run"]) == 0
    assert first == [
        snapshot(urls["identity"], employees),
        snapshot(urls["salon"], appointments),
    ]
