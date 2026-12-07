"""The two canary workflows, relate-forward.yml and relate-next.yml, try the newest Relate and
retire an hour before the submission deadline (2026-12-12T02:00:00Z), since a red scheduled run
after it would mark main's head while judges look. A gate job checks the time, and the check job
runs only while it isn't retired. This runs the gate's own text with the clock stood in for, on
both sides of the cutoff."""

from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from everyheir.rules import REPO_ROOT

WORKFLOWS = {"relate-forward.yml": "forward", "relate-next.yml": "next"}
RETIRED = "Retired before judging; the app pins Relate 1.5.0."
CUTOFF = datetime(2026, 12, 12, 1, 0, 0, tzinfo=UTC)
GATE = "needs.retire.outputs.retired == 'false'"


def jobs(name: str) -> dict[str, Any]:
    doc = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))
    found: dict[str, Any] = doc["jobs"]
    return found


def retire_script(name: str) -> str:
    (step,) = jobs(name)["retire"]["steps"]
    assert step["id"] == "retire" and step["name"] == "Retire at the submission deadline"
    script: str = step["run"]
    return script


def run(script: str, now: str | None, tmp_path: Path) -> tuple[int, str, str, str]:
    """Run the step as Actions does (bash -e), with GITHUB_OUTPUT and GITHUB_STEP_SUMMARY files."""
    output, summary = tmp_path / "output", tmp_path / "summary"
    output.write_text("")
    summary.write_text("")
    env = {"PATH": os.environ["PATH"], "GITHUB_OUTPUT": str(output)}
    env["GITHUB_STEP_SUMMARY"] = str(summary)
    if now is not None:
        env["CANARY_NOW"] = now
    done = subprocess.run(
        ["bash", "-e", "-c", script], env=env, capture_output=True, text=True, timeout=30
    )
    return done.returncode, output.read_text(), summary.read_text(), done.stdout + done.stderr


def test_the_gate_is_its_own_job_and_the_check_needs_it() -> None:
    """A retired run skips the check job whole, so no action is downloaded and nothing can fail.
    The gate job uses no action at all."""
    first = next(iter(WORKFLOWS))
    assert all(retire_script(name) == retire_script(first) for name in WORKFLOWS)
    for name, check in WORKFLOWS.items():
        found = jobs(name)
        assert set(found) == {"retire", check}, name
        assert not any("uses" in step for step in found["retire"]["steps"]), name
        # A failed gate leaves its output empty, which skips the check, and fails nothing.
        assert found["retire"]["continue-on-error"] is True, name
        assert found["retire"]["outputs"] == {"retired": "${{ steps.retire.outputs.retired }}"}
        assert found[check]["needs"] == "retire" and found[check]["if"] == GATE, name


def test_the_gate_retires_an_hour_before_the_deadline_longer_than_the_checks_run() -> None:
    """No run that passes the gate can still be running when judging starts at 02:00Z."""
    deadline = datetime(2026, 12, 12, 2, 0, 0, tzinfo=UTC)
    for name, check in WORKFLOWS.items():
        assert f"cutoff={CUTOFF:%Y-%m-%dT%H:%M:%SZ}" in retire_script(name)
        assert CUTOFF + timedelta(minutes=jobs(name)[check]["timeout-minutes"]) < deadline


@pytest.mark.parametrize(
    ("now", "retired"),
    [
        ("2026-12-11T00:00:00Z", False),
        ("2026-12-12T00:59:59Z", False),
        ("2026-12-12T01:00:00Z", True),
        ("2026-12-12T02:00:01Z", True),
        ("2026-12-18T09:00:00Z", True),
    ],
)
def test_the_step_retires_from_the_cutoff_on(now: str, retired: bool, tmp_path: Path) -> None:
    code, output, summary, printed = run(retire_script("relate-forward.yml"), now, tmp_path)
    assert code == 0, printed
    assert output == f"retired={'true' if retired else 'false'}\n"
    assert summary == (RETIRED + "\n" if retired else "")


def test_the_real_clock_gives_what_the_cutoff_says_today(tmp_path: Path) -> None:
    """Without a stand-in the step reads the clock itself, and agrees with this one, read just
    before and just after it so the second of the cutoff can't make it flaky."""
    before = datetime.now(UTC) >= CUTOFF
    code, output, _, printed = run(retire_script("relate-forward.yml"), None, tmp_path)
    after = datetime.now(UTC) >= CUTOFF
    assert code == 0, printed
    assert output in {f"retired={'true' if r else 'false'}\n" for r in (before, after)}


@pytest.mark.parametrize("now", ["2026-12-12", "tomorrow", "2026-12-12T01:00:00"])
def test_a_clock_that_isnt_a_utc_time_stops_the_step(now: str, tmp_path: Path) -> None:
    """A stand-in not in the form is refused, so a mistyped one can't pass as a time."""
    code, output, _, printed = run(retire_script("relate-forward.yml"), now, tmp_path)
    assert code == 2 and "not a UTC time" in printed
    assert output == ""
