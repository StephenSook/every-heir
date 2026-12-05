"""The green verdict refuses a blank record, a short count, a missing push run and any failure."""

from __future__ import annotations

import importlib.util
import re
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
    assert mg.notes([CI, quiet]) == ["E2E (e2e.yml) doesn't run on push to main: not required"]


def test_the_real_workflows_are_read_from_the_folder() -> None:
    folder = ROOT / ".github" / "workflows"
    found = mg.workflows(folder)
    assert found[0] == mg.Workflow("CI", REAL_JOBS, True, "ci.yml")
    assert sorted(w.file for w in found) == sorted(p.name for p in folder.glob("*.yml"))


def test_every_workflow_file_is_read_beside_ci(tmp_path: Path) -> None:
    """Not only ci.yml and e2e.yml: a workflow under any file name that runs on push is read,
    so a red run of it can't hide behind a green CI."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    (tmp_path / "ci.yml").write_text(ci, encoding="utf-8")
    (tmp_path / "public.yml").write_text(E2E_PUBLIC, encoding="utf-8")
    (tmp_path / "judge-monitor.yaml").write_text(E2E_PRIVATE, encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a workflow\n", encoding="utf-8")
    found = mg.workflows(tmp_path)
    assert [(w.file, w.name, w.runs_on_push_to("main")) for w in found] == [
        ("ci.yml", "CI", True),
        ("judge-monitor.yaml", "E2E", False),
        ("public.yml", "E2E", True),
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
    required = [w for w in mg.workflows_at(sha) if w.runs_on_push_to("main")]
    assert [w.file for w in required][:1] == ["ci.yml"] and len(required) >= 2
    base = "https://github.com/StephenSook/every-heir/actions/runs"
    ids = {w.name: 5 + n for n, w in enumerate(required)}
    runs = {i: push(run_id=i) | {"name": name, "head_sha": sha} for name, i in ids.items()}
    jobs = {ids[w.name]: jobs_of(*w.jobs) for w in required}
    checks = [
        check(job) | {"details_url": f"{base}/{ids[w.name]}/job/{n}"}
        for w in required
        for n, job in enumerate(w.jobs)
    ]

    def github(path: str) -> dict[str, Any]:
        if "/check-runs" in path:
            return {"check_runs": checks}
        if path.endswith("/jobs?per_page=100"):
            return {"jobs": jobs[int(path.split("/runs/")[1].split("/")[0])]}
        if "head_sha=" in path:
            return {"workflow_runs": []}
        run = int(path.rsplit("/", 1)[1])
        assert path == f"repos/{mg.REPO}/actions/runs/{run}", path
        return runs[run]

    monkeypatch.setattr(mg, "gh_json", github)
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "argv", ["main_green.py", sha])
    assert mg.main() == 0, capsys.readouterr().out

    def indexed(path: str) -> dict[str, Any]:
        if "head_sha=" in path:
            return {"workflow_runs": list(runs.values())}
        assert not re.search(r"/actions/runs/\d+$", path), f"a listed run is fetched again: {path}"
        return github(path)

    monkeypatch.setattr(mg, "gh_json", indexed)
    assert mg.main() == 0, capsys.readouterr().out
    # The same record with Public's run red is not green, whatever CI says.
    public = ids[required[1].name]
    runs[public] = runs[public] | {"conclusion": "failure"}
    assert mg.main() == 1
    assert f"push run {public}: completed/failure" in capsys.readouterr().out


# Public as #114 shards it: four matrix jobs and the `e2e` aggregator that needs them.
PUBLIC_SHARDED = """name: Public

on:
  push:
  workflow_dispatch:

jobs:
  e2e-shard:
    name: e2e shard ${{ matrix.shard }} of 4
    if: github.event.repository.private == false || inputs.run_public_jobs
    runs-on: ubuntu-24.04
    strategy:
      fail-fast: false
      matrix:
        shard: [1, 2, 3, 4]
    steps:
      - name: Browser suite (shard ${{ matrix.shard }} of 4)
        run: npm --prefix web run e2e -- --shard=${{ matrix.shard }}/4
  e2e:
    name: e2e
    needs: e2e-shard
    runs-on: ubuntu-24.04
  judge-path:
    name: judge path (no uv)
    runs-on: ubuntu-24.04
"""
SHARDS = [f"e2e shard {n} of 4" for n in (1, 2, 3, 4)]
PUBLIC_JOBS = [*SHARDS, "e2e", "judge path (no uv)"]


def public_push(conclusion: str = "success", run_id: int = 2) -> dict[str, Any]:
    return push(conclusion, run_id=run_id) | {"name": "Public"}


def test_a_matrix_job_counts_once_per_combination_from_the_file() -> None:
    public = mg.workflow_info(PUBLIC_SHARDED, "public.yml")
    assert public.jobs == PUBLIC_JOBS
    eight = PUBLIC_SHARDED.replace("shard: [1, 2, 3, 4]", "shard: [1, 2, 3, 4, 5, 6, 7, 8]")
    assert len(mg.workflow_info(eight, "public.yml").jobs) == 10
    block = PUBLIC_SHARDED.replace(
        "        shard: [1, 2, 3, 4]\n",
        "        shard:\n          - 1\n          - 2\n",
    )
    assert mg.workflow_info(block, "public.yml").jobs[:2] == [
        "e2e shard 1 of 4",
        "e2e shard 2 of 4",
    ]


def test_a_matrix_name_without_the_values_gets_them_in_parentheses() -> None:
    unnamed = PUBLIC_SHARDED.replace("    name: e2e shard ${{ matrix.shard }} of 4\n", "")
    assert mg.workflow_info(unnamed, "public.yml").jobs[:2] == ["e2e-shard (1)", "e2e-shard (2)"]
    plain = PUBLIC_SHARDED.replace("e2e shard ${{ matrix.shard }} of 4", "browser")
    assert mg.workflow_info(plain, "public.yml").jobs[:2] == ["browser (1)", "browser (2)"]


@pytest.mark.parametrize(
    "matrix",
    [
        "        shard: [1, 2]\n        include:\n          - shard: 3\n",
        "        shard: [1, 2]\n        exclude:\n          - shard: 2\n",
        "        shard: ${{ fromJSON(needs.plan.outputs.shards) }}\n",
    ],
)
def test_a_matrix_it_cannot_count_stops_the_verdict(matrix: str) -> None:
    text = PUBLIC_SHARDED.replace("        shard: [1, 2, 3, 4]\n", matrix)
    with pytest.raises(ValueError, match="can't count"):
        mg.workflow_info(text, "public.yml")


def test_a_job_with_no_name_counts_under_its_id() -> None:
    text = ONE_JOB + "  timing:\n    runs-on: ubuntu-24.04\n"
    assert mg.workflow_info(text, "ci.yml").jobs == ["checks", "timing"]


def test_a_push_branch_filter_decides_which_branches_need_the_workflow() -> None:
    bench = ONE_JOB.replace("  push:\n", '  push:\n    branches:\n      - "bench/**"\n')
    w = mg.workflow_info(bench, "time-first-answer.yml")
    assert w.on_push and not w.runs_on_push_to("main")
    assert w.runs_on_push_to("bench/a/b")
    inline = ONE_JOB.replace("  push:\n", "  push:\n    branches: [main, 'lane/*']\n")
    w = mg.workflow_info(inline, "ci.yml")
    assert w.runs_on_push_to("main") and w.runs_on_push_to("lane/x")
    assert not w.runs_on_push_to("lane/x/y") and not w.runs_on_push_to("other")
    ignore = ONE_JOB.replace("  push:\n", "  push:\n    branches-ignore:\n      - main\n")
    w = mg.workflow_info(ignore, "ci.yml")
    assert not w.runs_on_push_to("main") and w.runs_on_push_to("lane/x")
    tags = ONE_JOB.replace("  push:\n", "  push:\n    tags:\n      - v*\n")
    assert not mg.workflow_info(tags, "ci.yml").runs_on_push_to("main")
    assert mg.workflow_info(ONE_JOB, "ci.yml").runs_on_push_to("anything/at/all")


def test_a_paths_filter_stops_the_verdict() -> None:
    paths = ONE_JOB.replace("  push:\n", "  push:\n    paths:\n      - web/**\n")
    with pytest.raises(ValueError, match="paths"):
        mg.workflow_info(paths, "ci.yml")


SHARDED = mg.workflow_info(PUBLIC_SHARDED, "public.yml")
PUBLIC_CHECKS = [check(), *(check(name) for name in PUBLIC_JOBS)]
PUBLIC_GREEN = {1: jobs_of("checks"), 2: jobs_of(*PUBLIC_JOBS)}


def test_a_green_ci_and_a_green_public_pass() -> None:
    record = [push(), public_push()]
    assert mg.verdict_all(PUBLIC_CHECKS, record, [CI, SHARDED], 1, "main", PUBLIC_GREEN) == []


def test_a_red_public_is_not_green_even_when_ci_is() -> None:
    failed = {1: jobs_of("checks"), 2: jobs_of(*SHARDS, "judge path (no uv)")}
    failed[2].append(check("e2e", "failure"))
    checks = [*PUBLIC_CHECKS[:-2], check("e2e", "failure"), check("judge path (no uv)")]
    problems = mg.verdict_all(
        checks, [push(), public_push("failure")], [CI, SHARDED], 1, "main", failed
    )
    assert any("push run 2: completed/failure" in p for p in problems)
    assert any("job e2e: completed/failure" in p for p in problems)
    assert any("check e2e: completed/failure" in p for p in problems)


def test_a_missing_public_run_is_not_green() -> None:
    problems = mg.verdict_all([check()], [push()], [CI, SHARDED], 1, "main", {1: jobs_of("checks")})
    assert "no push-event Public run on main exists for this SHA" in problems
    assert "0 Public check-runs, floor is 6" in problems


def test_a_cancelled_shard_is_not_green() -> None:
    jobs = jobs_of("e2e shard 1 of 4", "e2e shard 2 of 4", "e2e shard 4 of 4", "e2e")
    jobs += [check("e2e shard 3 of 4", "cancelled"), check("judge path (no uv)")]
    checks = [c for c in PUBLIC_CHECKS if c["name"] != "e2e shard 3 of 4"]
    checks.append(check("e2e shard 3 of 4", "cancelled"))
    problems = mg.verdict_all(
        checks,
        [push(), public_push("cancelled")],
        [CI, SHARDED],
        1,
        "main",
        {1: jobs_of("checks"), 2: jobs},
    )
    assert any("job e2e shard 3 of 4: completed/cancelled" in p for p in problems)
    assert any("check e2e shard 3 of 4: completed/cancelled" in p for p in problems)


def test_a_shard_with_no_check_run_falls_below_the_floor() -> None:
    checks = [c for c in PUBLIC_CHECKS if c["name"] != "e2e shard 2 of 4"]
    jobs = {
        1: jobs_of("checks"),
        2: [j for j in jobs_of(*PUBLIC_JOBS) if j["name"] != "e2e shard 2 of 4"],
    }
    problems = mg.verdict_all(checks, [push(), public_push()], [CI, SHARDED], 1, "main", jobs)
    assert "5 Public check-runs, floor is 6" in problems
    assert "push run 2 has no job e2e shard 2 of 4" in problems


def test_every_workflow_that_runs_on_push_to_main_is_required() -> None:
    found = mg.workflows(ROOT / ".github" / "workflows")
    required = sorted(w.file for w in found if w.runs_on_push_to("main"))
    assert required == ["ci.yml", "public.yml"]
    assert found[0].file == "ci.yml"
    public = next(w for w in found if w.file == "public.yml")
    assert "e2e" in public.jobs and "judge path (no uv)" in public.jobs
