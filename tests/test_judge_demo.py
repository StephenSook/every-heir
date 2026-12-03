"""scripts/judge-demo.sh, the README's quick start: requirements.txt is uv.lock's export, the
uv branch prints the expected line, and without uv a Python older than 3.12 is refused by name
before anything is installed. The pip branch is proven by the submission kit's smoke test in
the default python:3.13-bookworm image (CHANGELOG)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from everyheir.rules import REPO_ROOT
from test_readme import fence_after, field, text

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


def test_with_relate_stdout_ends_with_the_readme_block() -> None:
    if shutil.which("relate") is None:
        if os.environ.get("CI"):
            pytest.fail("The relate CLI is not on PATH, and CI installs it.")
        pytest.skip("The relate CLI is required. CI installs it.")
    readme = text()
    run = subprocess.run(
        ["bash", str(SCRIPT)], cwd=REPO_ROOT, capture_output=True, text=True, timeout=300
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout.endswith(fence_after(readme, "J. C. Reed's row:"))
    assert run.stdout.endswith(fence_after(readme, "The last lines it prints:"))


def test_relate_command_matches_the_readme() -> None:
    command = fence_after(text(), "### Ask the store yourself").splitlines()[2].encode("utf-8")
    assert any(
        line.lstrip(b" ").partition(b" | ")[0] == command
        for line in SCRIPT.read_bytes().splitlines()
    )


def test_without_relate_it_prints_the_readme_install_line(tmp_path: Path) -> None:
    uv = shutil.which("uv")
    assert uv is not None
    (tmp_path / "uv").symlink_to(uv)
    path = f"{tmp_path}:{NO_UV_PATH}"
    assert shutil.which("relate", path=path) is None
    readme = text()
    run = subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": path},
        timeout=300,
    )
    assert run.returncode == 0, run.stderr
    assert field(readme, "JUDGE-EXPECTED", "text") in run.stdout.splitlines()
    last_line = run.stdout.splitlines()[-1]
    assert last_line.startswith("relate CLI is not on PATH.")
    assert "bash scripts/install-relate.sh" in last_line
    assert f'"{last_line}"' in readme.split("The last lines it prints:", 1)[1]


def test_a_failed_opinion_check_stops_the_script() -> None:
    run = subprocess.run(
        ["bash", str(SCRIPT), "--unknown-option"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 2, run.stderr
    assert "unrecognized arguments: --unknown-option" in run.stderr
    assert run.stdout == ""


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
