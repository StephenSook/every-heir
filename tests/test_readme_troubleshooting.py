"""Check the README's troubleshooting messages and fixes against the tools."""

from __future__ import annotations

import hashlib
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from everyheir import store
from everyheir.modeltest import command
from everyheir.rules import REPO_ROOT
from test_judge_demo import NO_UV_PATH, SCRIPT
from test_readme import fence_after, text
from test_relate_cli_block import fences

HEADING = "### Troubleshooting"
INSTALL = "### Install the relate CLI"
QUICK_START = "### Keyless quick start, without Docker"


def run(
    args: list[str], *, cwd: Path = REPO_ROOT, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=cwd,
        env=(dict(os.environ) if env is None else env) | {"DO_NOT_TRACK": "1"},
        capture_output=True,
        text=True,
        timeout=120,
    )


def troubleshooting_bullets() -> list[str]:
    readme = text()
    assert readme.splitlines().count(HEADING) == 1, "README needs one Troubleshooting heading"
    setup = readme.split("\n## Setup and run\n", 1)[1]
    install = setup.split(f"\n{INSTALL}\n", 1)[1]
    before, fixes = install.split(f"\n{HEADING}\n", 1)
    assert before.rstrip().endswith("License: Apache 2.0 (binary)\n```")
    assert re.findall(r"(?m)^#{2,3} .+$", fixes)[0] == "## Where the data lives"
    body = fixes.split("\n## Where the data lives\n", 1)[0].strip()
    items = [line for line in body.splitlines() if line]
    assert len(items) == 5 and all(line.startswith("- ") for line in items)
    return items


def test_troubleshooting_placement_and_order() -> None:
    for bullet, problem in zip(
        troubleshooting_bullets(),
        (
            "relate: command not found",
            "exit code 6",
            "this clone is shallow",
            "docker compose up --build",
            "older than 3.12 without uv",
        ),
        strict=True,
    ):
        assert problem in bullet


def test_missing_relate_message_and_install_link(tmp_path: Path) -> None:
    bullet = troubleshooting_bullets()[0]
    missing_shell, missing_demo, install, folder, export = re.findall(r"`([^`]+)`", bullet)
    assert install == "bash scripts/install-relate.sh"
    installer = REPO_ROOT / shlex.split(install)[1]
    assert installer.is_file()
    assert folder == "~/.local/bin"
    assert "dir=${1:-$HOME/.local/bin}" in installer.read_text(encoding="utf-8")
    # The installer warns when its folder isn't on PATH, and the README gives the line to add.
    assert export == 'export PATH="$HOME/.local/bin:$PATH"'
    assert "isn't on your PATH. Add it with: export PATH=" in installer.read_text(encoding="utf-8")
    assert INSTALL in text().splitlines()
    assert "[Install the relate CLI](#install-the-relate-cli)" in bullet
    assert f'"{missing_demo}"' in SCRIPT.read_text(encoding="utf-8")
    result = run(["/bin/bash", "-c", "relate"], env={"PATH": str(tmp_path)})
    assert result.returncode == 127
    assert result.stderr.strip().endswith(f": {missing_shell}")


def test_read_only_write_and_writable_copy(tmp_path: Path) -> None:
    bullet = troubleshooting_bullets()[1]
    (writable,) = re.findall(r"`([^`]+)`", bullet)
    assert "read-only" in bullet and "byte for byte" in bullet
    assert "exit code 6" in bullet
    write = fences("bash")[0].splitlines()[2].split(" > /dev/null", 1)[0]
    telemetry, *args = shlex.split(write)
    assert telemetry == "DO_NOT_TRACK=1" and "--read-only" in args
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    result = run(args)
    assert result.returncode == 6, result.stdout + result.stderr
    assert "WriteOnReadOnlyAccessDatabase" in result.stdout + result.stderr
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before

    assert args[-1] in writable and "--read-only" not in writable
    scratch = tmp_path / "example"
    (scratch / "data").mkdir(parents=True)
    shutil.copyfile(store.STORE, scratch / "data" / "every-heir.rl")
    result = run(
        ["bash", "-c", writable],
        cwd=scratch,
        env=dict(os.environ) | {"TMPDIR": str(tmp_path)},
    )
    assert result.returncode == 0, result.stderr
    (copy,) = tmp_path.glob("*/every-heir.rl")
    assert hashlib.sha256(copy.read_bytes()).hexdigest() != before
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before


def test_shallow_clone_message_and_fix(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    check, message, fetch = re.findall(r"`([^`]+)`", troubleshooting_bullets()[2])
    assert check == "uv run everyheir model-test --check"
    assert fetch == "git fetch --unshallow"
    clone = tmp_path / "shallow clone"
    result = run(["git", "clone", "--depth", "1", REPO_ROOT.as_uri(), str(clone)])
    assert result.returncode == 0, result.stderr
    assert command.main(["--check"], clone) == 1
    output = capsys.readouterr().out
    assert [line for line in output.splitlines() if line.startswith("PROBLEM:")] == [message]
    result = run(shlex.split(fetch), cwd=clone)
    assert result.returncode == 0, result.stderr
    result = run(["git", "rev-parse", "--is-shallow-repository"], cwd=clone)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "false"


def test_compose_message_command_and_quick_start_link() -> None:
    bullet = troubleshooting_bullets()[3]
    build, variable, message, fix = re.findall(r"`([^`]+)`", bullet)
    assert build == "docker compose up --build"
    assert variable == "EVERY_HEIR_BUILD_SHA"
    compose = (REPO_ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert f"${{{variable}:?{message}}}" in compose
    assert fix == 'EVERY_HEIR_BUILD_SHA="$(git rev-parse HEAD)" docker compose up --build'
    assert fix == fence_after(text(), "### Docker Compose").strip()
    assert QUICK_START in text().splitlines()
    assert "(#keyless-quick-start-without-docker)" in bullet


def test_compose_config_requires_the_build_sha() -> None:
    if shutil.which("docker") is None:
        if "CI" in os.environ:
            pytest.fail("Docker is required in CI")
        pytest.skip("Docker is not on PATH")

    build, variable, message, _ = re.findall(r"`([^`]+)`", troubleshooting_bullets()[3])
    config = [*shlex.split(build)[:2], "config"]
    env = dict(os.environ) | {"COMPOSE_DISABLE_ENV_FILE": "1"}
    env.pop(variable, None)
    missing = run(config, env=env)
    assert missing.returncode != 0 and message in missing.stderr, missing.stderr

    head = run(["git", "rev-parse", "HEAD"])
    assert head.returncode == 0, head.stderr
    sha = head.stdout.strip()
    assert re.fullmatch(r"[0-9a-f]{40}", sha)
    present = run(config, env=env | {variable: sha})
    assert present.returncode == 0, present.stderr
    assert sha in present.stdout


def test_old_python_message_and_override(tmp_path: Path) -> None:
    bullet = troubleshooting_bullets()[4]
    demo, message, variable, fix = re.findall(r"`([^`]+)`", bullet)
    assert demo == "bash scripts/judge-demo.sh"
    assert variable == "PYTHON"
    assert fix == f"{variable}=python3.12 {demo}"
    assert "exits 2" in bullet
    assert f"python=${{{variable}:-python3}}" in SCRIPT.read_text(encoding="utf-8")
    assert shutil.which("uv", path=NO_UV_PATH) is None
    old = tmp_path / "python-old"
    old.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    old.chmod(0o755)
    env = {"PATH": NO_UV_PATH, "HOME": os.environ["HOME"], variable: str(old)}
    result = run(shlex.split(demo), env=env)
    assert result.returncode == 2, result.stderr
    assert message.endswith("python3")
    assert result.stderr.splitlines() == [message.removesuffix("python3") + str(old)]
