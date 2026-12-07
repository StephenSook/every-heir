"""The two canary workflows, relate-forward.yml and relate-next.yml, try the newest Relate and
retire at the submission deadline, 2026-12-12T02:00:00Z. After it, a red scheduled run would mark
main's head while judges look. Each workflow's first step checks the time and every later step
runs only while it isn't retired. This runs that step's own text with the clock stood in for, on
both sides of the deadline."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from everyheir.rules import REPO_ROOT

WORKFLOWS = ("relate-forward.yml", "relate-next.yml")
RETIRED = "Retired after the submission deadline; the app pins Relate 1.5.0."
GATE = "steps.retire.outputs.retired == 'false'"


def steps(name: str) -> list[dict[str, Any]]:
    doc = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))
    (job,) = doc["jobs"].values()
    found: list[dict[str, Any]] = job["steps"]
    return found


def retire_script(name: str) -> str:
    first = steps(name)[0]
    assert first["id"] == "retire" and first["name"] == "Retire at the submission deadline"
    script: str = first["run"]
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


def test_both_workflows_carry_the_same_step_and_gate_every_later_step() -> None:
    assert retire_script(WORKFLOWS[0]) == retire_script(WORKFLOWS[1])
    for name in WORKFLOWS:
        later = steps(name)[1:]
        assert later and all(step.get("if") == GATE for step in later), name


@pytest.mark.parametrize(
    ("now", "retired"),
    [
        ("2026-12-11T00:00:00Z", False),
        ("2026-12-12T01:59:59Z", False),
        ("2026-12-12T02:00:00Z", True),
        ("2026-12-12T02:00:01Z", True),
        ("2026-12-18T09:00:00Z", True),
    ],
)
def test_the_step_retires_from_the_deadline_on(now: str, retired: bool, tmp_path: Path) -> None:
    code, output, summary, printed = run(retire_script(WORKFLOWS[0]), now, tmp_path)
    assert code == 0, printed
    assert output == f"retired={'true' if retired else 'false'}\n"
    assert summary == (RETIRED + "\n" if retired else "")


def test_the_real_clock_today_still_runs_the_check(tmp_path: Path) -> None:
    """Before the deadline the step reads the clock itself and leaves the check running."""
    code, output, _, printed = run(retire_script(WORKFLOWS[0]), None, tmp_path)
    assert code == 0, printed
    assert output in ("retired=false\n", "retired=true\n")


@pytest.mark.parametrize("now", ["2026-12-12", "tomorrow", "2026-12-12T02:00:00", ""])
def test_a_clock_that_isnt_a_utc_time_stops_the_step(now: str, tmp_path: Path) -> None:
    """An empty value falls back to the real clock; anything else not in the form is refused,
    so a mistyped stand-in can't pass as a time either way."""
    code, output, _, printed = run(retire_script(WORKFLOWS[0]), now, tmp_path)
    if now == "":
        assert code == 0
        return
    assert code == 2 and "not a UTC time" in printed
    assert output == ""
