"""The workflows that only run once the repo is public: the browser suite, the README's quick start
from a clean Python image without uv, the uv path on Windows, and the daily judge monitor. Plus
SECURITY.md. Read as text, like tests/test_ci_config.py."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = (ROOT / ".github" / "workflows" / "public.yml").read_text(encoding="utf-8")
MONITOR = (ROOT / ".github" / "workflows" / "judge-monitor.yml").read_text(encoding="utf-8")
GATE = "if: github.event.repository.private == false || inputs.run_public_jobs"


def job(text: str, name: str) -> str:
    """One job's block: from its name to the next job's name."""
    jobs = "\n" + text.split("\njobs:\n", 1)[1]
    after = jobs.split(f"\n  {name}:\n", 1)[1]
    return re.split(r"(?m)^  [a-z][a-z0-9-]*:$", after)[0]


def runs(text: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"^\s+run: (?!\|)(.+)$", text, re.M)]


def test_the_public_jobs_are_the_three_and_each_waits_for_a_public_repo() -> None:
    jobs = PUBLIC.split("\njobs:\n", 1)[1]
    assert re.findall(r"(?m)^  ([a-z][a-z0-9-]*):$", jobs) == [
        "e2e",
        "judge-path",
        "judge-path-windows",
    ]
    for name in ("e2e", "judge-path", "judge-path-windows"):
        assert GATE in job(PUBLIC, name), name


def test_they_can_be_run_by_hand_on_the_private_repo() -> None:
    assert re.search(
        r"run_public_jobs:\n\s+description: .+\n\s+type: boolean\n\s+default: false", PUBLIC
    )


def test_the_browser_suite_builds_then_runs_every_browser_the_config_names() -> None:
    e2e = job(PUBLIC, "e2e")
    config = (ROOT / "web" / "playwright.config.ts").read_text(encoding="utf-8")
    browsers = re.search(r"\(\[(.+?)\] as const\)\.flatMap", config)
    assert browsers is not None
    for browser in re.findall(r"'(\w+)'", browsers[1]):
        assert browser in e2e, browser
    steps = runs(e2e)
    assert steps.index("npm --prefix web run build") < steps.index("npm --prefix web run e2e")
    assert "uv sync --frozen" in steps


def test_the_judge_path_runs_the_readme_steps_on_a_clean_python_image() -> None:
    path = job(PUBLIC, "judge-path")
    assert "container: python:3.13-bookworm" in path
    assert "setup-uv" not in path
    steps = runs(path)
    order = [
        'bash scripts/judge-demo.sh > "$RUNNER_TEMP/demo.txt"',
        'python3 -I scripts/judge_path_check.py "$RUNNER_TEMP/demo.txt"',
        ".venv-pip/bin/python -I scripts/verify.py",
    ]
    assert [step for step in steps if step in order] == order
    assert "fetch-depth: 0" in path


def test_the_windows_path_keeps_committed_line_endings_and_utf8() -> None:
    windows = job(PUBLIC, "judge-path-windows")
    assert "runs-on: windows-2025" in windows
    assert windows.index("git config --global core.autocrlf false") < windows.index(
        "actions/checkout@"
    )
    assert 'PYTHONUTF8: "1"' in windows
    steps = runs(windows)
    assert 'bash scripts/judge-demo.sh > "$RUNNER_TEMP/demo.txt"' in steps
    assert "uv run --frozen python -I scripts/verify.py" in steps


def test_the_monitor_runs_daily_takes_a_wrong_url_and_skips_while_private() -> None:
    assert re.search(r"schedule:\n\s+- cron: \"\d+ \d+ \* \* \*\"", MONITOR)
    assert re.search(r"page_url:\n\s+description: .+\n\s+required: false", MONITOR)
    assert "PAGE_URL: ${{ inputs.page_url }}" in MONITOR
    assert "python3 -I scripts/judge_monitor.py" in runs(MONITOR)
    # A wrong page_url runs even on the private repo, so the proof that it fails can run any time.
    assert "if: steps.visibility.outputs.private == 'false' || inputs.page_url != ''" in MONITOR


def test_the_monitor_names_the_scripts_retirement_date() -> None:
    spec = importlib.util.spec_from_file_location(
        "judge_monitor", ROOT / "scripts" / "judge_monitor.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert f"after {module.RETIRE_AFTER.isoformat()}" in MONITOR


def test_security_md_points_at_private_reporting_and_holds_no_address() -> None:
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "Report a vulnerability" in security
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", security)
