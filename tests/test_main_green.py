"""The green verdict refuses a blank record, a short count, a missing push run and any failure."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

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


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    )
    return out.stdout.strip()


ONE_JOB = """name: CI

on:
  push:

jobs:
  checks:
    name: checks
    runs-on: ubuntu-24.04
"""
TWO_JOBS = (
    ONE_JOB
    + """  web:
    name: web
    runs-on: ubuntu-24.04
"""
)


def test_an_older_sha_is_judged_by_its_own_workflows_from_a_newer_tree(tmp_path: Path) -> None:
    """The floor comes from the workflow committed at the SHA, not from the working tree: a
    tree that has since gained a job still judges the older commit on one job."""
    repo = tmp_path / "repo"
    folder = repo / ".github" / "workflows"
    folder.mkdir(parents=True)
    git(repo.parent, "init", "-q", str(repo))
    (folder / "ci.yml").write_text(ONE_JOB, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "one")
    older = git(repo, "rev-parse", "HEAD")
    (folder / "ci.yml").write_text(TWO_JOBS, encoding="utf-8")
    (folder / "e2e.yml").write_text(E2E_PUBLIC, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "two")
    newer = git(repo, "rev-parse", "HEAD")
    # The working tree is the newer commit; both SHAs are judged from it.
    assert mg.workflows(folder)[0].jobs == ["checks", "web"]
    (old_ci,) = mg.workflows_at(older, repo)
    assert old_ci == mg.Workflow("CI", ["checks"], True, "ci.yml")
    assert mg.verdict_all([check()], [push()], [old_ci], 1, "main", GREEN_JOBS) == []
    new_ci, new_e2e = mg.workflows_at(newer, repo)
    assert new_ci.jobs == ["checks", "web"] and new_e2e.file == "e2e.yml"
    short = mg.verdict_all([check()], [push()], [new_ci], 1, "main", GREEN_JOBS)
    assert any("floor is 2" in p for p in short)


def test_a_sha_that_cannot_be_read_fails_and_never_reads_as_no_workflows(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    git(tmp_path, "init", "-q", str(repo))
    (repo / "README.md").write_text("x\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "no ci")
    with pytest.raises(ValueError, match=r"no \.github/workflows/ci\.yml"):
        mg.workflows_at(git(repo, "rev-parse", "HEAD"), repo)
    with pytest.raises(ValueError, match="can't read"):
        mg.workflows_at("0" * 40, repo)
    folder = repo / ".github" / "workflows"
    folder.mkdir(parents=True)
    (folder / "e2e.yml").write_text(E2E_PUBLIC, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "e2e only")
    with pytest.raises(ValueError, match=r"no \.github/workflows/ci\.yml"):
        mg.workflows_at(git(repo, "rev-parse", "HEAD"), repo)


def test_the_real_repo_judges_the_commit_before_the_web_job_on_one_job() -> None:
    added = git(
        ROOT, "log", "-n1", "--format=%H", "-S", "\n  web:\n", "--", ".github/workflows/ci.yml"
    )
    assert added
    (before,) = [w for w in mg.workflows_at(f"{added}^", ROOT) if w.file == "ci.yml"]
    assert before.jobs == ["checks"]
    (now,) = [w for w in mg.workflows_at(added, ROOT) if w.file == "ci.yml"]
    assert now.jobs == REAL_JOBS


def test_main_reads_the_floor_from_the_sha_it_judges(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """End to end with GitHub faked: one green checks job passes the commit before the web job
    and fails the commit that added it, from the same working tree."""
    added = git(
        ROOT, "log", "-n1", "--format=%H", "-S", "\n  web:\n", "--", ".github/workflows/ci.yml"
    )
    older = git(ROOT, "rev-parse", f"{added}^")

    def github(path: str) -> dict[str, Any]:
        if "/check-runs" in path:
            return {"check_runs": [check()]}
        if "/jobs" in path:
            return {"jobs": jobs_of("checks")}
        return {"workflow_runs": [push()]}

    monkeypatch.setattr(mg, "gh_json", github)
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "argv", ["main_green.py", older])
    assert mg.main() == 0
    assert "floor 1," in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["main_green.py", added])
    assert mg.main() == 1
    assert "floor is 2" in capsys.readouterr().out


def test_run_ids_come_from_the_check_runs_details_urls() -> None:
    base = "https://github.com/StephenSook/every-heir/actions/runs"
    checks = [
        check() | {"details_url": f"{base}/46934405365/job/143651947554"},
        check("web") | {"details_url": f"{base}/46934405365/job/143651947766"},
        check("e2e") | {"details_url": f"{base}/7/job/8"},
        check("Socket Security") | {"details_url": "https://socket.dev/report/1"},
        check("other ci") | {"details_url": "https://ci.example.com/runs/99"},
        check("no url"),
    ]
    assert mg.run_ids(checks) == [7, 46934405365]


def test_main_finds_a_push_run_the_runs_by_sha_list_has_not_indexed_yet(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub's runs-by-SHA list can lag minutes behind a run that has already finished, while
    the check-runs name their run. Each named run is fetched by id, so a finished run counts."""
    sha = git(ROOT, "rev-parse", "HEAD")
    url = "https://github.com/StephenSook/every-heir/actions/runs/5/job/6"
    (ci,) = [w for w in mg.workflows_at(sha) if w.file == "ci.yml"]
    run = push(run_id=5) | {"head_sha": sha}

    def github(path: str) -> dict[str, Any]:
        if "/check-runs" in path:
            return {"check_runs": [check(name) | {"details_url": url} for name in ci.jobs]}
        if path.endswith("/jobs?per_page=100"):
            return {"jobs": jobs_of(*ci.jobs)}
        if "head_sha=" in path:
            return {"workflow_runs": []}
        assert path == f"repos/{mg.REPO}/actions/runs/5", path
        return run

    monkeypatch.setattr(mg, "gh_json", github)
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "argv", ["main_green.py", sha])
    assert mg.main() == 0, capsys.readouterr().out

    def indexed(path: str) -> dict[str, Any]:
        if "head_sha=" in path:
            return {"workflow_runs": [run]}
        assert not path.endswith("/actions/runs/5"), "a listed run is fetched again"
        return github(path)

    monkeypatch.setattr(mg, "gh_json", indexed)
    assert mg.main() == 0, capsys.readouterr().out
