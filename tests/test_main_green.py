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


def push(conclusion: str = "success", branch: str = "main", run_id: int = 1) -> dict[str, Any]:
    return {
        "id": run_id,
        "event": "push",
        "name": "CI",
        "head_branch": branch,
        "status": "completed",
        "conclusion": conclusion,
    }


def jobs_of(*names: str, conclusion: str = "success") -> list[dict[str, Any]]:
    return [check(n, conclusion) for n in names]


GREEN_JOBS = {1: jobs_of("checks")}


def test_a_complete_green_record_passes() -> None:
    assert mg.verdict([check()], [push()], JOBS, 1, "main", GREEN_JOBS) == []


def test_a_blank_record_is_not_green() -> None:
    problems = mg.verdict([], [], JOBS, 1, "main", {})
    assert any("no push-event" in p for p in problems)
    assert any("floor is 1" in p for p in problems)


def test_a_failed_check_is_not_green() -> None:
    failed = {1: jobs_of("checks", conclusion="failure")}
    assert mg.verdict([check(conclusion="failure")], [push("failure")], JOBS, 1, "main", failed)


def test_an_in_progress_check_is_not_green() -> None:
    running = {"name": "checks", "status": "in_progress", "conclusion": None}
    assert mg.verdict([running], [push()], JOBS, 1, "main", GREEN_JOBS)


def test_pr_checks_alone_do_not_satisfy_a_two_run_floor() -> None:
    assert mg.verdict([check()], [push()], JOBS, 2, "main", GREEN_JOBS)


def test_a_cron_probe_failure_is_ignored() -> None:
    probe = [check(), check("probe", "failure")]
    assert mg.verdict(probe, [push()], JOBS, 1, "main", GREEN_JOBS) == []


def test_a_green_feature_branch_push_does_not_make_main_green() -> None:
    feature = [push(branch="lane/engine-slice1")]
    problems = mg.verdict([check()], feature, JOBS, 1, "main", GREEN_JOBS)
    assert any("no push-event CI run on main" in p for p in problems)


def test_the_push_run_itself_must_hold_every_expected_job() -> None:
    problems = mg.verdict([check()], [push()], JOBS, 1, "main", {1: []})
    assert any("run 1 has no job checks" in p for p in problems)


def test_a_failed_job_on_the_push_run_is_not_green() -> None:
    failed = {1: jobs_of("checks", conclusion="failure")}
    problems = mg.verdict([check()], [push()], JOBS, 1, "main", failed)
    assert any("run 1 job checks" in p for p in problems)


def test_job_names_come_from_the_real_workflow() -> None:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert mg.ci_job_names(text) == JOBS
