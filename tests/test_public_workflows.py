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


def test_the_public_jobs_each_wait_for_a_public_repo() -> None:
    jobs = PUBLIC.split("\njobs:\n", 1)[1]
    assert re.findall(r"(?m)^  ([a-z][a-z0-9-]*):$", jobs) == [
        "e2e-shard",
        "e2e",
        "judge-path",
        "judge-path-macos",
        "judge-path-windows",
    ]
    for name in ("e2e-shard", "judge-path", "judge-path-macos", "judge-path-windows"):
        assert GATE in job(PUBLIC, name), name
    # The check runs after every shard, whatever they did, but only where the shards run.
    assert (
        "if: always() && (github.event.repository.private == false || inputs.run_public_jobs)"
        in job(PUBLIC, "e2e")
    )


def test_they_can_be_run_by_hand_on_the_private_repo() -> None:
    assert re.search(
        r"run_public_jobs:\n\s+description: .+\n\s+type: boolean\n\s+default: false", PUBLIC
    )


SHARD_RUN = "npm --prefix web run e2e -- --shard=${{ matrix.shard }}/4"


def test_the_browser_suite_builds_then_runs_every_browser_the_config_names() -> None:
    e2e = job(PUBLIC, "e2e-shard")
    config = (ROOT / "web" / "playwright.config.ts").read_text(encoding="utf-8")
    browsers = re.search(r"\(\[(.+?)\] as const\)\.flatMap", config)
    assert browsers is not None
    for browser in re.findall(r"'(\w+)'", browsers[1]):
        assert browser in e2e, browser
    steps = runs(e2e)
    assert steps.index("npm --prefix web run build") < steps.index(SHARD_RUN)
    assert "uv sync --frozen" in steps


def test_the_suite_runs_in_four_shards_that_all_run_and_keep_their_own_traces() -> None:
    shards = job(PUBLIC, "e2e-shard")
    assert "name: e2e shard ${{ matrix.shard }} of 4" in shards
    assert re.search(r"fail-fast: false\n\s+matrix:\n\s+shard: \[1, 2, 3, 4\]\n", shards)
    # Every shard index once, and the count the run command divides by.
    assert SHARD_RUN in runs(shards)
    artifact = "e2e-test-results-shard-${{ matrix.shard }}-attempt-${{ github.run_attempt }}"
    assert f"name: {artifact}" in shards
    # The project list and workers are the config's, the same as one run.
    assert "--project" not in shards and "--workers" not in shards


def test_the_e2e_check_passes_only_when_every_shard_passed() -> None:
    check = job(PUBLIC, "e2e")
    assert "name: e2e\n" in check
    assert "needs: e2e-shard\n" in check
    assert "SHARDS: ${{ needs.e2e-shard.result }}" in check
    assert '  test "$SHARDS" = success\n' in check
    # Each shard on its own, from the run's job list, for as many shards as the matrix holds.
    assert "actions: read" in check
    assert "jobs?filter=latest&per_page=100" in check
    shards = re.search(r"shard: \[([\d, ]+)\]", job(PUBLIC, "e2e-shard"))
    assert shards is not None
    count = len(shards[1].split(","))
    assert f'python3 -I scripts/e2e_shards_check.py "$RUNNER_TEMP/jobs.json" {count}\n' in check
    assert f"--shard=${{{{ matrix.shard }}}}/{count}" in job(PUBLIC, "e2e-shard")
    # Both checks always run: neither step can be switched off with its own if.
    each = check.split("- name: Each shard ran its browser suite and passed\n", 1)[1]
    each = each.split("\n      - name: ", 1)[0]
    assert "if:" not in each
    combined = check.split("- name: The shards' combined result is success\n", 1)[1]
    assert combined.startswith("        if: always()\n")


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


def test_the_macos_path_runs_the_readme_steps_with_python_alone() -> None:
    """A Mac with Python 3.13 and no uv: the demo's PATH holds only the system tools, the relate
    CLI and that Python, so it builds .venv-pip as a judge's Mac without uv would."""
    mac = job(PUBLIC, "judge-path-macos")
    assert "runs-on: macos-15" in mac
    assert 'python-version: "3.13"' in mac
    assert 'env PATH="$RUNNER_TEMP/relate-bin:$pythonLocation/bin:/usr/bin:/bin"' in mac
    assert "test -x .venv-pip/bin/python" in mac
    assert "python3 -I scripts/judge_path_check.py" in mac
    assert "run: .venv-pip/bin/python -I scripts/verify.py" in mac
