"""Check the forward workflow and run its script against the committed store."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess

import pytest

from everyheir.rules import REPO_ROOT
from test_readme import fence_after

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "relate-forward.yml"
SCRIPT = "scripts/relate_forward.sh"


def test_the_workflow_runs_daily_and_allows_a_manual_expectation() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    triggers = re.search(r"(?ms)^on:\n(.*?)(?=^\S|\Z)", workflow)
    assert triggers is not None
    assert sorted(re.findall(r"(?m)^  (\S+):", triggers[1])) == [
        "schedule",
        "workflow_dispatch",
    ]
    assert len(re.findall(r"(?m)^    - cron:", triggers[1])) == 1
    cron = re.search(r'(?m)^    - cron: "([0-9]{1,2}) ([0-9]{1,2}) \* \* \*"$', triggers[1])
    assert cron is not None
    assert 1 <= int(cron[1]) <= 59
    assert 0 <= int(cron[2]) <= 23
    assert re.search(
        r'(?m)^      expect:\n(?:^        [^\n]+\n)*^        default: "5/8"$', triggers[1]
    )


def test_the_dispatch_input_reaches_the_shell_through_env() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "EXPECT: ${{ inputs.expect || '5/8' }}" in workflow
    runs = re.findall(r"(?ms)^        run: (.*?)(?=^ {0,8}\S|\Z)", workflow)
    assert runs
    for run in runs:
        assert not re.search(r"\$\{\{[^}]*\binputs\.", run)


def test_the_workflow_installs_the_latest_relate_and_runs_the_check() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "uv pip install --upgrade relate-db" in workflow
    assert "gh api repos/relatedb/relate/releases/latest" in workflow
    assert ".digest" in workflow
    assert "sha256sum --check" in workflow
    assert workflow.rstrip().endswith('run: bash scripts/relate_forward.sh "$EXPECT"')


def test_the_script_uses_the_readme_holdings_command() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    command = fence_after(readme, "### Ask the store yourself").splitlines()[2]
    assert command.encode("utf-8") in (REPO_ROOT / SCRIPT).read_bytes().splitlines()


def run(expect: str) -> subprocess.CompletedProcess[str]:
    if shutil.which("relate") is None:
        if os.environ.get("CI"):
            pytest.fail("relate CLI is not on PATH, and CI installs it")
        pytest.skip("relate CLI is not on PATH")
    env = dict(os.environ)
    env.pop("RELATE_PREVIEW", None)
    return subprocess.run(
        ["bash", SCRIPT, expect],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )


def test_the_script_prints_the_reed_row_when_the_share_matches() -> None:
    result = run("5/8")
    assert result.returncode == 0, result.stdout + result.stderr
    rows = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    assert any(
        row.get("owner") == "jc-reed"
        and row.get("name") == "J. C. Reed"
        and f"{row.get('num')}/{row.get('den')}" == "5/8"
        for row in rows
    )
    assert "J. C. Reed holds 5/8" in result.stdout.splitlines()


def test_the_script_reports_the_found_and_expected_shares_when_they_differ() -> None:
    result = run("3/8")
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert any(
        all(word in line for word in ("J. C. Reed", "5/8", "3/8")) for line in output.splitlines()
    )


def test_the_script_rejects_an_invalid_expectation() -> None:
    result = run("x; true")
    output = result.stdout + result.stderr
    assert result.returncode == 2, output
    assert "usage:" in output.lower()
