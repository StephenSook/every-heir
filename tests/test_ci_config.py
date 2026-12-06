"""The local gate runs exactly what CI runs, and CI runs on pinned images and pinned actions."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
GITLEAKS_ARGS = "git --redact --log-opts=--all ."


def ci_commands() -> list[str]:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    return [m.group(1).strip() for m in re.finditer(r"^\s+run: (?!\|)(.+)$", text, re.M)]


def local_commands() -> list[str]:
    text = (ROOT / "scripts" / "ci_local.sh").read_text(encoding="utf-8")
    return [m.group(1).strip() for m in re.finditer(r"^step \S+ (.+)$", text, re.M)]


def test_the_local_gate_runs_the_same_commands_as_ci_in_the_same_order() -> None:
    local = local_commands()
    assert local[-1] == f"gitleaks {GITLEAKS_ARGS}"
    assert ci_commands() == local[:-1]
    assert len(local) >= 14


def test_ci_and_the_local_gate_scan_the_same_history() -> None:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert f'gitleaks" {GITLEAKS_ARGS}' in text


def test_every_job_runs_on_a_pinned_image() -> None:
    """ubuntu-24.04 everywhere, and windows-2025 and macos-15 only for the public workflow's
    Windows and macOS judge paths. Never a -latest image, which moves under a workflow without a
    commit."""
    assert WORKFLOWS
    for workflow in WORKFLOWS:
        images = re.findall(r"runs-on:\s*(\S+)", workflow.read_text(encoding="utf-8"))
        assert images, workflow.name
        allowed = (
            {"ubuntu-24.04", "windows-2025", "macos-15"} if workflow.name == "public.yml" else set()
        )
        assert set(images) - allowed <= {"ubuntu-24.04"}, (workflow.name, images)
        assert "ubuntu-24.04" in images, (workflow.name, images)


def test_every_action_is_pinned_to_a_commit() -> None:
    for workflow in WORKFLOWS:
        uses = re.findall(r"uses:\s*(\S+)", workflow.read_text(encoding="utf-8"))
        for ref in uses:
            assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), (workflow.name, ref)


def test_the_uv_version_is_pinned() -> None:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert re.search(r'version: "\d+\.\d+\.\d+"', text)


def ci_text() -> str:
    return (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def test_ci_runs_the_python_checks_and_the_web_job() -> None:
    jobs = ci_text().split("\njobs:\n", 1)[1]
    assert re.findall(r"(?m)^  ([a-z][a-z-]*):$", jobs) == ["checks", "web"]


def test_the_web_job_pins_node_and_runs_the_page_checks_on_a_locked_install() -> None:
    web = ci_text().split("\n  web:\n", 1)[1]
    assert 'node-version: "22.14.0"' in web
    assert re.findall(r"(?m)^\s+run: (.+)$", web) == [
        "npm --prefix web ci",
        "npm --prefix web run lint",
        "npm --prefix web run typecheck",
        "npm --prefix web test",
        "npm --prefix web run build",
    ]


def test_the_local_gate_skips_web_steps_only_when_told_to_and_says_so(tmp_path: Path) -> None:
    """Where Node can't run, CI_LOCAL_SKIP_WEB=1 lets the local gate pass without the web
    steps, and prints NOT RUN for each, so CI's web job is their only check. Nothing else
    skips them, and no other step can be skipped."""
    text = (ROOT / "scripts" / "ci_local.sh").read_text(encoding="utf-8")
    start = text.index("step() {")
    body = text[start : text.index("\n}\n", start) + 3]

    def run(skip: str, name: str, command: str) -> str:
        script = f"logs={tmp_path}; failed=0; skipped=0\n{body}\nstep {name} {command}\n"
        script += 'echo "failed=$failed skipped=$skipped"'
        env = {**os.environ, "CI_LOCAL_SKIP_WEB": skip}
        return subprocess.run(
            ["bash", "-c", script], env=env, capture_output=True, text=True, check=True
        ).stdout

    assert "failed=1 skipped=0" in run("", "webtests", "false")
    assert "failed=0 skipped=0" in run("", "webtests", "true")
    skipped = run("1", "webtests", "false")
    assert "failed=0 skipped=1" in skipped and "NOT RUN" in skipped
    assert "failed=1 skipped=0" in run("1", "tests", "false")
    assert "failed=1 skipped=0" in run("yes", "webtests", "false")
    assert "NOT RUN" in text[text.index("\n}\n", start) :]


def test_ci_checks_the_suite_left_data_unchanged_right_after_the_tests() -> None:
    commands = ci_commands()
    assert commands[commands.index("uv run pytest -n auto") + 1] == "scripts/data_unchanged.sh"


def test_the_data_check_fails_on_a_changed_or_new_file_under_data(tmp_path: Path) -> None:
    script = ROOT / "scripts" / "data_unchanged.sh"
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, env=env)

    def run() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(script)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )

    git("init", "-q")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "store.rl").write_text("committed\n", encoding="utf-8")
    git("add", "data/store.rl")
    git(
        "-c",
        "user.name=Kit Control",
        "-c",
        "user.email=control@example.invalid",
        "commit",
        "-q",
        "--no-gpg-sign",
        "-m",
        "Add fixture",
    )
    assert run().returncode == 0
    (tmp_path / "data" / "store.rl").write_text("changed by a test\n", encoding="utf-8")
    changed = run()
    assert changed.returncode == 1 and "differ from the commit" in changed.stderr
    git("checkout", "--", "data/store.rl")
    (tmp_path / "data" / "left-behind.json").write_text("{}\n", encoding="utf-8")
    left = run()
    assert left.returncode == 1 and "data/left-behind.json" in left.stderr


def test_the_ci_jobs_allow_thirty_minutes_and_run_the_tests_in_parallel() -> None:
    """The checks job reached its old 15-minute cap on a passing run as the suite grew."""
    text = ci_text()
    assert re.findall(r"timeout-minutes: (\d+)", text) == ["30", "30"]
    assert "uv run pytest -n auto" in ci_commands()
    assert re.search(r'"pytest-xdist==\d+\.\d+\.\d+"', (ROOT / "pyproject.toml").read_text("utf-8"))
