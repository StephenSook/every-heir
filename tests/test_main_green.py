"""The green verdict refuses a blank record, a short count, a missing push run and any failure."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("main_green", ROOT / "scripts" / "main_green.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mg = load()
JOBS = ["checks"]


def check(name: str = "checks", conclusion: str = "success") -> dict[str, Any]:
    return {"name": name, "status": "completed", "conclusion": conclusion}


def push(conclusion: str = "success") -> dict[str, Any]:
    return {"id": 1, "event": "push", "name": "CI", "status": "completed", "conclusion": conclusion}


def test_a_complete_green_record_passes() -> None:
    assert mg.verdict([check()], [push()], JOBS, 1) == []


def test_a_blank_record_is_not_green() -> None:
    problems = mg.verdict([], [], JOBS, 1)
    assert any("no push-event" in p for p in problems)
    assert any("floor is 1" in p for p in problems)


def test_a_failed_check_is_not_green() -> None:
    assert mg.verdict([check(conclusion="failure")], [push("failure")], JOBS, 1)


def test_an_in_progress_check_is_not_green() -> None:
    running = {"name": "checks", "status": "in_progress", "conclusion": None}
    assert mg.verdict([running], [push()], JOBS, 1)


def test_pr_checks_alone_do_not_satisfy_a_two_run_floor() -> None:
    assert mg.verdict([check()], [push()], JOBS, 2)


def test_a_cron_probe_failure_is_ignored() -> None:
    assert mg.verdict([check(), check("probe", "failure")], [push()], JOBS, 1) == []


def test_job_names_come_from_the_real_workflow() -> None:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert mg.ci_job_names(text) == JOBS
