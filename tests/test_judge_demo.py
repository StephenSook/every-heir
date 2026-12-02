"""scripts/judge-demo.sh, the README's quick start: requirements.txt is uv.lock's export, the
uv branch prints the expected line, and without uv a Python older than 3.12 is refused by name
before anything is installed. The pip branch is proven by the submission kit's smoke test in
the default python:3.13-bookworm image (CHANGELOG)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from everyheir.rules import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "judge-demo.sh"
EXPORT = ["uv", "export", "--frozen", "--no-dev", "--no-emit-project", "--no-header"]
NO_UV_PATH = "/usr/bin:/bin"


def test_requirements_txt_is_the_uv_lock_export() -> None:
    run = subprocess.run(EXPORT, cwd=REPO_ROOT, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    assert "relate-db==1.5.0 \\" in run.stdout and "--hash=sha256:" in run.stdout
    assert (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8") == run.stdout


def test_with_uv_it_prints_the_readme_line() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    expected = readme.split("<!-- JUDGE-EXPECTED:START -->\n```text\n")[1].split("\n")[0]
    run = subprocess.run(
        ["bash", str(SCRIPT)], cwd=REPO_ROOT, capture_output=True, text=True, timeout=300
    )
    assert run.returncode == 0, run.stderr
    assert expected in run.stdout.splitlines()


def test_without_uv_an_old_python_is_refused_by_name(tmp_path: Path) -> None:
    assert shutil.which("uv", path=NO_UV_PATH) is None
    old = tmp_path / "python-old"
    old.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    old.chmod(0o755)
    env = {"PATH": NO_UV_PATH, "HOME": os.environ["HOME"], "PYTHON": str(old)}
    before = (REPO_ROOT / ".venv-pip").exists()
    run = subprocess.run(
        ["bash", str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True, env=env, timeout=60
    )
    assert run.returncode == 2
    assert f"judge-demo: needs uv, or Python 3.12 or later as {old}" in run.stderr
    assert run.stdout == ""
    assert (REPO_ROOT / ".venv-pip").exists() == before
