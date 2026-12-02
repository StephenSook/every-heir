"""The green verdict refuses a blank record, a short count, a missing push run and any failure."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("main_green", ROOT / "scripts" / "main_green.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # A dataclass looks its module up in sys.modules while the class is made.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


mg = load()
JOBS = ["checks"]
# The jobs the real ci.yml defines: the Python checks and the page's web job.
REAL_JOBS = ["checks", "web"]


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
    assert mg.ci_job_names(text) == REAL_JOBS


E2E_PRIVATE = """name: E2E

on:
  workflow_dispatch:
  pull_request:
    types: [labeled]

jobs:
  e2e:
    name: e2e
    runs-on: ubuntu-24.04
  judge-path:
    name: judge-path
    runs-on: ubuntu-24.04
"""
E2E_PUBLIC = E2E_PRIVATE.replace(
    "on:\n  workflow_dispatch:\n", "on:\n  push:\n  workflow_dispatch:\n"
)


def test_a_workflow_file_gives_its_name_jobs_and_whether_it_runs_on_push() -> None:
    private = mg.workflow_info(E2E_PRIVATE, "e2e.yml")
    assert (private.name, private.jobs, private.on_push) == ("E2E", ["e2e", "judge-path"], False)
    assert mg.workflow_info(E2E_PUBLIC, "e2e.yml").on_push
    for inline in (
        "on: push\n",
        "on: [push, workflow_dispatch]\n",
        "on: [ workflow_dispatch, push ]\n",
    ):
        text = E2E_PRIVATE.replace(
            "on:\n  workflow_dispatch:\n  pull_request:\n    types: [labeled]\n", inline
        )
        assert mg.workflow_info(text, "e2e.yml").on_push, inline
    assert not mg.workflow_info(
        E2E_PRIVATE.replace("  workflow_dispatch:\n", "  workflow_dispatch:\n  # push: later\n"),
        "e2e.yml",
    ).on_push


def e2e_push(conclusion: str = "success") -> dict[str, Any]:
    return push(conclusion, run_id=2) | {"name": "E2E"}


CI = mg.Workflow("CI", ["checks"], True, "ci.yml")
E2E = mg.Workflow("E2E", ["e2e", "judge-path"], True, "e2e.yml")
ALL_GREEN = {1: jobs_of("checks"), 2: jobs_of("e2e", "judge-path")}
ALL_CHECKS = [check(), check("e2e"), check("judge-path")]


def test_e2e_joins_the_verdict_and_the_floor_once_it_runs_on_push() -> None:
    both = [CI, E2E]
    assert mg.verdict_all(ALL_CHECKS, [push(), e2e_push()], both, 1, "main", ALL_GREEN) == []
    missing = mg.verdict_all([check()], [push()], both, 1, "main", {1: jobs_of("checks")})
    assert any("no push-event E2E run on main" in p for p in missing)
    assert any(
        "1 E2E check-runs, floor is 2" in p or "0 E2E check-runs, floor is 2" in p for p in missing
    )
    failed = {1: jobs_of("checks"), 2: jobs_of("e2e") + jobs_of("judge-path", conclusion="failure")}
    problems = mg.verdict_all(ALL_CHECKS, [push(), e2e_push("failure")], both, 1, "main", failed)
    assert any("job judge-path" in p for p in problems)


def test_a_workflow_not_run_on_push_is_noted_and_not_required() -> None:
    quiet = mg.Workflow("E2E", ["e2e", "judge-path"], False, "e2e.yml")
    assert mg.verdict_all([check()], [push()], [CI, quiet], 1, "main", GREEN_JOBS) == []
    assert mg.notes([CI, quiet]) == [
        "E2E (e2e.yml) does not run on push: check e2e, judge-path on this SHA by name"
    ]


def test_the_real_workflows_are_read_from_the_folder() -> None:
    found = mg.workflows(ROOT / ".github" / "workflows")
    assert found[0] == mg.Workflow("CI", REAL_JOBS, True, "ci.yml")
    assert all(w.file in mg.FILES for w in found)


def test_a_committed_e2e_workflow_is_read_beside_ci(tmp_path: Path) -> None:
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    (tmp_path / "ci.yml").write_text(ci, encoding="utf-8")
    (tmp_path / "e2e.yml").write_text(E2E_PUBLIC, encoding="utf-8")
    (tmp_path / "judge-monitor.yml").write_text(E2E_PUBLIC, encoding="utf-8")
    found = mg.workflows(tmp_path)
    assert [(w.file, w.name, w.on_push) for w in found] == [
        ("ci.yml", "CI", True),
        ("e2e.yml", "E2E", True),
    ]


def test_the_real_ci_is_green_only_with_both_jobs() -> None:
    (ci,) = [w for w in mg.workflows(ROOT / ".github" / "workflows") if w.file == "ci.yml"]
    both = {1: jobs_of("checks", "web")}
    assert mg.verdict([check(), check("web")], [push()], ci.jobs, 1, "main", both) == []
    only = mg.verdict([check()], [push()], ci.jobs, 1, "main", {1: jobs_of("checks")})
    assert any("floor is 2" in p for p in only)
    assert any("job web" in p for p in only)
