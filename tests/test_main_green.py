"""The green verdict refuses a blank record, a short count, a missing push run and any failure,
reads every workflow that runs on push, and binds each run, job and check-run by identity."""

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
SHA = "a" * 40
# The jobs the real ci.yml defines: the Python checks and the page's web job.
REAL_JOBS = ["checks", "web"]
RUNS_URL = f"https://github.com/{mg.REPO}/actions/runs"
Piece = tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]


def check(
    name: str = "checks",
    conclusion: str | None = "success",
    cid: int = 101,
    status: str = "completed",
    rid: int = 1,
) -> dict[str, Any]:
    return {
        "id": cid,
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "details_url": f"{RUNS_URL}/{rid}/job/{cid}",
    }


def job(name: str, cid: int, conclusion: str | None = "success", status: str = "completed"):  # type: ignore[no-untyped-def]
    return {
        "id": cid,
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "check_run_url": f"https://api.github.com/repos/{mg.REPO}/check-runs/{cid}",
    }


def ran(
    w: Any,
    rid: int,
    branch: str = "main",
    *,
    jobs: list[str] | None = None,
    conclusion: str = "success",
    event: str = "push",
    sha: str = SHA,
) -> Piece:
    """A run of `w` with one job and one check-run per expected job, all green unless changed."""
    names = w.jobs if jobs is None else jobs
    record = {
        "id": rid,
        "name": w.name,
        "path": w.path,
        "event": event,
        "head_branch": branch,
        "head_sha": sha,
        "status": "completed",
        "conclusion": conclusion,
    }
    cids = [rid * 1000 + i for i in range(len(names))]
    return (
        record,
        [job(n, c) for n, c in zip(names, cids, strict=True)],
        [check(n, cid=c, rid=rid) for n, c in zip(names, cids, strict=True)],
    )


def judge(
    found: list[Any],
    *pieces: Piece,
    runs: int = 1,
    branch: str = "main",
    extra: tuple[dict[str, Any], ...] = (),
) -> list[str]:
    checks = [c for p in pieces for c in p[2]] + list(extra)
    run_jobs = {p[0]["id"]: p[1] for p in pieces}
    problems: list[str] = mg.verdict_all(
        checks, [p[0] for p in pieces], found, runs, branch, run_jobs, SHA
    )
    return problems


CI = mg.Workflow("CI", ["checks"], True, "ci.yml")
CI2 = mg.Workflow("CI", REAL_JOBS, True, "ci.yml")


def test_a_complete_green_record_passes() -> None:
    assert judge([CI], ran(CI, 1)) == []


def test_a_blank_record_is_not_green() -> None:
    problems = judge([CI])
    assert "no push-event run of ci.yml on main exists for this SHA" in problems
    assert "0 green push runs of ci.yml for this SHA, need 1" in problems
    assert "0 CI check-runs, floor is 1" in problems


def test_a_failed_check_is_not_green() -> None:
    piece = ran(CI, 1)
    piece[2][0]["conclusion"] = "failure"
    assert "check checks: completed/failure" in judge([CI], piece)


def test_an_in_progress_check_is_not_green() -> None:
    piece = ran(CI, 1)
    piece[2][0].update(status="in_progress", conclusion=None)
    assert "check checks: in_progress/None" in judge([CI], piece)


def test_one_push_run_does_not_satisfy_a_two_run_floor() -> None:
    problems = judge([CI], ran(CI, 1), runs=2)
    assert "1 green push runs of ci.yml for this SHA, need 2" in problems
    assert "1 CI check-runs, floor is 2" in problems


def test_a_lane_push_run_at_the_same_sha_fills_the_second_slot() -> None:
    assert judge([CI], ran(CI, 1), ran(CI, 2, "lane/x"), runs=2) == []


def test_a_dispatch_run_never_fills_a_slot() -> None:
    dispatch = ran(CI, 2, "main", event="workflow_dispatch")
    problems = judge([CI], ran(CI, 1), dispatch, runs=2)
    assert "1 green push runs of ci.yml for this SHA, need 2" in problems


def test_a_red_lane_run_at_the_same_sha_does_not_fail_main() -> None:
    assert judge([CI], ran(CI, 1), ran(CI, 2, "lane/x", conclusion="failure")) == []


def test_a_cron_probe_failure_is_ignored() -> None:
    monitor = mg.Workflow("Judge monitor", ["monitor"], False, "judge-monitor.yml")
    probe = ran(monitor, 3, event="schedule")
    probe[2][0]["conclusion"] = "failure"
    assert judge([CI, monitor], ran(CI, 1), probe) == []


def test_a_green_feature_branch_push_does_not_make_main_green() -> None:
    problems = judge([CI], ran(CI, 1, "feature/x"))
    assert "no push-event run of ci.yml on main exists for this SHA" in problems


def test_the_push_run_itself_must_hold_every_expected_job() -> None:
    assert "push run 1 has no job web" in judge([CI2], ran(CI2, 1, jobs=["checks"]))


def test_a_failed_job_on_the_push_run_is_not_green() -> None:
    piece = ran(CI2, 1)
    piece[1][1]["conclusion"] = "failure"
    assert "push run 1 job web: completed/failure" in judge([CI2], piece)


def test_a_run_of_another_sha_never_counts() -> None:
    problems = judge([CI], ran(CI, 1, sha="b" * 40))
    assert "no push-event run of ci.yml on main exists for this SHA" in problems


def test_two_files_with_one_display_name_need_a_run_each() -> None:
    """Runs are found by the workflow file's path, so a green run of ci.yml can't stand in for
    public.yml just because both are called CI."""
    twin = mg.Workflow("CI", ["checks"], True, "public.yml")
    problems = judge([CI, twin], ran(CI, 1))
    assert "no push-event run of public.yml on main exists for this SHA" in problems
    assert judge([CI, twin], ran(CI, 1), ran(twin, 2)) == []


def test_a_same_named_check_run_from_another_workflow_counts_for_nothing() -> None:
    """Each job is joined to its own check-run by id, so a check called `checks` that some
    other workflow made can't fill the floor."""
    record, jobs, _ = ran(CI, 1)
    stranger = check("checks", cid=999, rid=77)
    problems = judge([CI], (record, jobs, []), extra=(stranger,))
    assert "push run 1 job checks: no check-run on this commit" in problems
    assert "0 CI check-runs, floor is 1" in problems


def test_a_check_run_listed_twice_stops_the_verdict() -> None:
    piece = ran(CI, 1)
    assert judge([CI], piece, extra=(dict(piece[2][0]),)) == ["check-run 1000 is listed twice"]


def test_no_workflow_on_push_is_not_green() -> None:
    quiet = mg.Workflow("CI", ["checks"], False, "ci.yml")
    assert judge([quiet], ran(CI, 1)) == [
        "no workflow runs on push to main, so nothing proves this SHA"
    ]


@pytest.mark.parametrize("runs", [0, -1])
def test_a_run_floor_below_one_is_refused(runs: int) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        judge([CI], runs=runs)


@pytest.mark.parametrize("runs", ["0", "-2"])
def test_the_cli_refuses_a_run_floor_below_one(
    runs: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["main_green.py", "HEAD", "--runs", runs])
    with pytest.raises(SystemExit) as stopped:
        mg.main()
    assert stopped.value.code == 2
    assert "must be at least 1" in capsys.readouterr().err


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
ON_BLOCK = "on:\n  workflow_dispatch:\n  pull_request:\n    types: [labeled]\n"


def test_a_workflow_file_gives_its_name_jobs_and_whether_it_runs_on_push() -> None:
    private = mg.workflow_info(E2E_PRIVATE, "e2e.yml")
    assert (private.name, private.jobs, private.on_push) == ("E2E", ["e2e", "judge-path"], False)
    assert mg.workflow_info(E2E_PUBLIC, "e2e.yml").on_push
    for form in (
        "on: push\n",
        "on: [push, workflow_dispatch]\n",
        "on: [ workflow_dispatch, push ]\n",
        "on:\n  - workflow_dispatch\n  - push\n",
        '"on":\n  push:\n',
        "on:\n  push: # every branch\n",
    ):
        assert mg.workflow_info(E2E_PRIVATE.replace(ON_BLOCK, form), "e2e.yml").on_push, form
    assert not mg.workflow_info(
        E2E_PRIVATE.replace("  workflow_dispatch:\n", "  workflow_dispatch:\n  # push: later\n"),
        "e2e.yml",
    ).on_push


@pytest.mark.parametrize(
    ("on", "reason"),
    [
        ("", "no on: block"),
        ('on: push\n"on": push\n', "no single on: block"),
        ("on: 3\n", "can't read the on: block"),
        ("on:\n  push: [main]\n", "can't read the push trigger"),
        ("on:\n  push:\n    branch: main\n", "can't read the push key branch"),
    ],
)
def test_a_trigger_it_cannot_read_stops_the_verdict(on: str, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        mg.workflow_info(E2E_PRIVATE.replace(ON_BLOCK, on), "e2e.yml")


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


def with_push(body: str) -> Any:
    return mg.workflow_info(ONE_JOB.replace("  push:\n", f"  push:\n{body}"), "ci.yml")


def test_a_push_branch_filter_decides_which_branches_need_the_workflow() -> None:
    bench = with_push('    branches:\n      - "bench/**"\n')
    assert bench.on_push and not bench.runs_on_push_to("main")
    assert bench.runs_on_push_to("bench/a/b")
    inline = with_push("    branches: [main, 'lane/*']\n")
    assert inline.runs_on_push_to("main") and inline.runs_on_push_to("lane/x")
    assert not inline.runs_on_push_to("lane/x/y") and not inline.runs_on_push_to("other")
    ignore = with_push("    branches-ignore:\n      - main\n")
    assert not ignore.runs_on_push_to("main") and ignore.runs_on_push_to("lane/x")
    assert not with_push("    tags:\n      - v*\n").runs_on_push_to("main")
    assert mg.workflow_info(ONE_JOB, "ci.yml").runs_on_push_to("anything/at/all")


def test_an_indentless_or_commented_branch_list_still_reads_main() -> None:
    """Valid YAML a hand parser misses: a list under its key at the key's own indent, and a
    comment after an item. Both name main."""
    assert with_push("    branches:\n    - main\n").runs_on_push_to("main")
    assert with_push("    branches:\n      - main # main only\n").runs_on_push_to("main")
    assert with_push("    branches: main\n").runs_on_push_to("main")


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("    paths:\n      - web/**\n", "paths"),
        ("    paths-ignore:\n      - docs/**\n", "paths"),
        ("    branches: [main]\n    branches-ignore: [x]\n", "both branches and branches-ignore"),
        ("    branches: ['!main']\n", "can't match the branch filter"),
        ("    branches: [1]\n", "can't read the branches filter"),
    ],
)
def test_a_push_filter_it_cannot_judge_stops_the_verdict(body: str, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        with_push(body)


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


def test_a_matrix_job_counts_once_per_combination_from_the_file() -> None:
    assert mg.workflow_info(PUBLIC_SHARDED, "public.yml").jobs == PUBLIC_JOBS
    eight = PUBLIC_SHARDED.replace("shard: [1, 2, 3, 4]", "shard: [1, 2, 3, 4, 5, 6, 7, 8]")
    assert len(mg.workflow_info(eight, "public.yml").jobs) == 10
    block = PUBLIC_SHARDED.replace(
        "        shard: [1, 2, 3, 4]\n", "        shard:\n          - 1\n          - 2\n"
    )
    assert mg.workflow_info(block, "public.yml").jobs[:3] == [
        "e2e shard 1 of 4",
        "e2e shard 2 of 4",
        "e2e",
    ]


def test_a_quoted_second_axis_multiplies_the_legs() -> None:
    two = PUBLIC_SHARDED.replace(
        "    name: e2e shard ${{ matrix.shard }} of 4\n",
        "    name: e2e ${{ matrix.shard }} on ${{ matrix.os }}\n",
    ).replace(
        "        shard: [1, 2, 3, 4]\n", "        shard: [1, 2]\n        'os': [linux, mac]\n"
    )
    assert mg.workflow_info(two, "public.yml").jobs[:4] == [
        "e2e 1 on linux",
        "e2e 1 on mac",
        "e2e 2 on linux",
        "e2e 2 on mac",
    ]


def test_a_matrix_name_without_the_values_gets_them_in_parentheses() -> None:
    unnamed = PUBLIC_SHARDED.replace("    name: e2e shard ${{ matrix.shard }} of 4\n", "")
    assert mg.workflow_info(unnamed, "public.yml").jobs[:2] == ["e2e-shard (1)", "e2e-shard (2)"]
    plain = PUBLIC_SHARDED.replace("e2e shard ${{ matrix.shard }} of 4", "browser")
    assert mg.workflow_info(plain, "public.yml").jobs[:2] == ["browser (1)", "browser (2)"]
    flags = PUBLIC_SHARDED.replace("shard: [1, 2, 3, 4]", "shard: [true, false]").replace(
        "e2e shard ${{ matrix.shard }} of 4", "flag"
    )
    assert mg.workflow_info(flags, "public.yml").jobs[:2] == ["flag (true)", "flag (false)"]


@pytest.mark.parametrize(
    ("matrix", "reason"),
    [
        ("        shard: [1, 2]\n        include:\n          - shard: 3\n", "include"),
        ("        shard: [1, 2]\n        exclude:\n          - shard: 2\n", "exclude"),
        ("        ${{ fromJSON(needs.plan.outputs.matrix) }}\n", "can't count"),
        ("        shard: ${{ fromJSON(needs.plan.outputs.shards) }}\n", "can't count"),
        ("        shard: [[1, 2], [3]]\n", "can't count a matrix value"),
        ("        shard: [1.5, 2]\n", "can't count a matrix value"),
        ("        shard: []\n", "can't count the matrix key"),
        ("        other: [1, 2]\n", "names matrix.shard"),
    ],
)
def test_a_matrix_it_cannot_count_stops_the_verdict(matrix: str, reason: str) -> None:
    text = PUBLIC_SHARDED.replace("        shard: [1, 2, 3, 4]\n", matrix)
    if matrix.lstrip().startswith("${{"):
        text = text.replace("      matrix:\n" + matrix, f"      matrix: {matrix.strip()}\n")
    with pytest.raises(ValueError, match=reason):
        mg.workflow_info(text, "public.yml")


def test_a_job_with_no_name_counts_under_its_id_even_with_a_comment() -> None:
    text = ONE_JOB + "  timing: # unnamed job\n    runs-on: ubuntu-24.04\n"
    assert mg.workflow_info(text, "ci.yml").jobs == ["checks", "timing"]


def test_a_reusable_workflow_job_stops_the_verdict() -> None:
    text = ONE_JOB + "  shared:\n    uses: ./.github/workflows/shared.yml\n"
    with pytest.raises(ValueError, match="reusable workflow"):
        mg.workflow_info(text, "ci.yml")


SHARDED = mg.workflow_info(PUBLIC_SHARDED, "public.yml")


def test_a_green_ci_and_a_green_public_pass() -> None:
    assert judge([CI, SHARDED], ran(CI, 1), ran(SHARDED, 2)) == []


def test_a_red_public_is_not_green_even_when_ci_is() -> None:
    public = ran(SHARDED, 2, conclusion="failure")
    aggregator = PUBLIC_JOBS.index("e2e")
    public[1][aggregator]["conclusion"] = "failure"
    public[2][aggregator]["conclusion"] = "failure"
    problems = judge([CI, SHARDED], ran(CI, 1), public)
    assert "push run 2: completed/failure" in problems
    assert "push run 2 job e2e: completed/failure" in problems
    assert "check e2e: completed/failure" in problems


def test_a_missing_public_run_is_not_green() -> None:
    problems = judge([CI, SHARDED], ran(CI, 1))
    assert "no push-event run of public.yml on main exists for this SHA" in problems
    assert "0 Public check-runs, floor is 6" in problems


def test_a_cancelled_shard_is_not_green() -> None:
    public = ran(SHARDED, 2, conclusion="cancelled")
    public[1][2]["conclusion"] = "cancelled"
    public[2][2]["conclusion"] = "cancelled"
    problems = judge([CI, SHARDED], ran(CI, 1), public)
    assert "push run 2 job e2e shard 3 of 4: completed/cancelled" in problems
    assert "check e2e shard 3 of 4: completed/cancelled" in problems


def test_a_shard_with_no_job_falls_below_the_floor() -> None:
    public = ran(SHARDED, 2, jobs=[n for n in PUBLIC_JOBS if n != "e2e shard 2 of 4"])
    problems = judge([CI, SHARDED], ran(CI, 1), public)
    assert "push run 2 has no job e2e shard 2 of 4" in problems
    assert "0 Public check-runs, floor is 6" in problems


def test_two_jobs_sharing_a_name_need_two_jobs() -> None:
    twins = mg.Workflow("CI", ["build", "build"], True, "ci.yml")
    problems = judge([twins], ran(twins, 1, jobs=["build"]))
    assert "push run 1 has 1 jobs named build, needs 2" in problems
    assert judge([twins], ran(twins, 1)) == []


def test_the_real_workflows_are_read_from_the_folder() -> None:
    folder = ROOT / ".github" / "workflows"
    found = mg.workflows(folder)
    assert found[0] == mg.Workflow("CI", REAL_JOBS, True, "ci.yml")
    assert sorted(w.file for w in found) == sorted(p.name for p in folder.glob("*.yml"))


def test_every_workflow_that_runs_on_push_to_main_is_required() -> None:
    found = mg.workflows(ROOT / ".github" / "workflows")
    assert sorted(w.file for w in found if w.runs_on_push_to("main")) == ["ci.yml", "public.yml"]
    public = next(w for w in found if w.file == "public.yml")
    # Public as #114 shards it: the floor is the matrix's four legs, the aggregator and the two
    # judge paths, read from the committed file.
    assert public.jobs == [
        *SHARDS,
        "e2e",
        "judge path (no uv)",
        "judge path (macOS, no uv)",
        "judge path (Windows, uv)",
    ]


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


def test_a_workflow_not_run_on_push_is_noted_and_not_required() -> None:
    quiet = mg.Workflow("E2E", ["e2e", "judge-path"], False, "e2e.yml")
    assert judge([CI, quiet], ran(CI, 1)) == []
    assert mg.notes([CI, quiet]) == ["E2E (e2e.yml) doesn't run on push to main: not required"]


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    )
    return out.stdout.strip()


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
    assert mg.workflows(folder)[0].jobs == ["checks", "web"]
    (old_ci,) = mg.workflows_at(older, repo)
    assert old_ci == mg.Workflow("CI", ["checks"], True, "ci.yml")
    assert judge([old_ci], ran(old_ci, 1)) == []
    new_ci, new_e2e = mg.workflows_at(newer, repo)
    assert new_ci.jobs == ["checks", "web"] and new_e2e.file == "e2e.yml"
    short = judge([new_ci], ran(new_ci, 1, jobs=["checks"]))
    assert "push run 1 has no job web" in short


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


def web_added() -> str:
    added = git(
        ROOT, "log", "-n1", "--format=%H", "-S", "\n  web:\n", "--", ".github/workflows/ci.yml"
    )
    assert added
    return added


def test_the_real_repo_judges_the_commit_before_the_web_job_on_one_job() -> None:
    added = web_added()
    (before,) = [w for w in mg.workflows_at(f"{added}^", ROOT) if w.file == "ci.yml"]
    assert before.jobs == ["checks"]
    (now,) = [w for w in mg.workflows_at(added, ROOT) if w.file == "ci.yml"]
    assert now.jobs == REAL_JOBS


class FakeGitHub:
    """GitHub's REST answers for a set of runs, paged the way the API pages them."""

    def __init__(self, pieces: list[Piece], *, list_runs: bool = True) -> None:
        self.runs = {p[0]["id"]: p[0] for p in pieces}
        self.jobs = {p[0]["id"]: p[1] for p in pieces}
        self.checks = [c for p in pieces for c in p[2]]
        self.list_runs = list_runs
        self.by_id: list[int] = []

    @staticmethod
    def page(items: list[dict[str, Any]], key: str, path: str) -> dict[str, Any]:
        number = int(re.search(r"[?&]page=(\d+)", path).group(1))  # type: ignore[union-attr]
        size = int(re.search(r"[?&]per_page=(\d+)", path).group(1))  # type: ignore[union-attr]
        return {"total_count": len(items), key: items[(number - 1) * size : number * size]}

    def __call__(self, path: str) -> dict[str, Any]:
        if "/check-runs?" in path:
            return self.page(self.checks, "check_runs", path)
        jobs = re.search(r"/actions/runs/(\d+)/jobs\?", path)
        if jobs:
            return self.page(self.jobs[int(jobs.group(1))], "jobs", path)
        if "/actions/runs?head_sha=" in path:
            listed = list(self.runs.values()) if self.list_runs else []
            return self.page(listed, "workflow_runs", path)
        one = re.search(r"/actions/runs/(\d+)$", path)
        assert one, path
        self.by_id.append(int(one.group(1)))
        return self.runs[int(one.group(1))]


def green_pieces(sha: str, drop: str | None = None) -> list[Piece]:
    """A green push run on main for every workflow that runs on push at `sha`."""
    required = [w for w in mg.workflows_at(sha, ROOT) if w.runs_on_push_to("main")]
    return [
        ran(w, 5 + n, jobs=[j for j in w.jobs if j != drop], sha=sha)
        for n, w in enumerate(required)
    ]


def run_main(monkeypatch: pytest.MonkeyPatch, fake: FakeGitHub, *args: str) -> int:
    monkeypatch.setattr(mg, "gh_json", fake)
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "argv", ["main_green.py", *args])
    code: int = mg.main()
    return code


def test_main_reads_the_floor_from_the_sha_it_judges(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """End to end with GitHub faked: a record without the web job passes the commit before the
    web job and fails the commit that added it, from the same working tree."""
    added = web_added()
    older = git(ROOT, "rev-parse", f"{added}^")
    assert run_main(monkeypatch, FakeGitHub(green_pieces(older)), older) == 0, capsys.readouterr()
    capsys.readouterr()
    assert run_main(monkeypatch, FakeGitHub(green_pieces(added, drop="web")), added) == 1
    assert "has no job web" in capsys.readouterr().out


def test_run_ids_come_from_the_check_runs_details_urls() -> None:
    checks = [
        check() | {"details_url": f"{RUNS_URL}/46934405365/job/143651947554"},
        check("web") | {"details_url": f"{RUNS_URL}/46934405365/job/143651947766"},
        check("e2e") | {"details_url": f"{RUNS_URL}/7/job/8"},
        check("Socket Security") | {"details_url": "https://socket.dev/report/1"},
        check("other ci") | {"details_url": "https://ci.example.com/runs/99"},
        check("no url") | {"details_url": None},
    ]
    assert mg.run_ids(checks) == [7, 46934405365]


def test_main_finds_a_push_run_the_runs_by_sha_list_has_not_indexed_yet(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub's runs-by-SHA list can lag minutes behind a run that has already finished, while
    the check-runs name their run. Each named run is fetched by id, so a finished run counts."""
    sha = git(ROOT, "rev-parse", "HEAD")
    pieces = green_pieces(sha)
    assert len(pieces) >= 2
    lagging = FakeGitHub(pieces, list_runs=False)
    assert run_main(monkeypatch, lagging, sha) == 0, capsys.readouterr().out
    assert sorted(lagging.by_id) == sorted(p[0]["id"] for p in pieces)
    indexed = FakeGitHub(pieces)
    assert run_main(monkeypatch, indexed, sha) == 0, capsys.readouterr().out
    assert indexed.by_id == [], "a listed run is fetched again"
    # The same record with Public's run red is not green, whatever CI says.
    pieces[1][0]["conclusion"] = "failure"
    assert run_main(monkeypatch, FakeGitHub(pieces), sha) == 1
    assert f"push run {pieces[1][0]['id']}: completed/failure" in capsys.readouterr().out


BIG = mg.Workflow("CI", [f"job {n}" for n in range(101)], True, "ci.yml")


def read_back(fake: FakeGitHub, monkeypatch: pytest.MonkeyPatch, run: int) -> list[str]:
    monkeypatch.setattr(mg, "gh_json", fake)
    checks = mg.gh_pages(f"repos/{mg.REPO}/commits/{SHA}/check-runs?filter=latest", "check_runs")
    jobs = mg.gh_pages(f"repos/{mg.REPO}/actions/runs/{run}/jobs?filter=latest", "jobs")
    assert len(checks) == len(jobs) == 101
    problems: list[str] = mg.verdict_all(
        checks, list(fake.runs.values()), [BIG], 1, "main", {run: jobs}, SHA
    )
    return problems


def test_a_green_run_of_101_jobs_reads_both_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    assert read_back(FakeGitHub([ran(BIG, 1)]), monkeypatch, 1) == []


def test_a_red_job_on_the_second_page_is_not_green(monkeypatch: pytest.MonkeyPatch) -> None:
    piece = ran(BIG, 1)
    piece[1][100]["conclusion"] = "failure"
    piece[2][100]["conclusion"] = "failure"
    problems = read_back(FakeGitHub([piece]), monkeypatch, 1)
    assert "push run 1 job job 100: completed/failure" in problems
    assert "check job 100: completed/failure" in problems


def test_a_page_that_cannot_be_read_stops_the_verdict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mg, "gh_json", lambda path: {"message": "Bad credentials"})
    with pytest.raises(ValueError, match="can't read page 1"):
        mg.gh_pages("repos/x/commits/y/check-runs", "check_runs")
    short = {"total_count": 3, "check_runs": [check(cid=1), check(cid=2)]}

    def first_page_only(path: str) -> dict[str, Any]:
        return short if re.search(r"[?&]page=1$", path) else short | {"check_runs": []}

    monkeypatch.setattr(mg, "gh_json", first_page_only)
    with pytest.raises(ValueError, match="read 2 of 3"):
        mg.gh_pages("repos/x/commits/y/check-runs", "check_runs")
    # A page that repeats the last one adds nothing, so the read ends instead of looping.
    monkeypatch.setattr(mg, "gh_json", lambda path: short)
    with pytest.raises(ValueError, match="read 2 of 3"):
        mg.gh_pages("repos/x/commits/y/check-runs", "check_runs")


def test_main_says_not_green_when_github_cannot_be_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(path: str) -> dict[str, Any]:
        raise subprocess.CalledProcessError(1, ["gh", "api", path])

    assert run_main(monkeypatch, broken, "HEAD") == 1  # type: ignore[arg-type]
    assert "NOT GREEN" in capsys.readouterr().out


def committed(tmp_path: Path, files: dict[str, str]) -> tuple[Path, str]:
    """A repo with these files under .github/workflows, committed; returns it and the SHA."""
    repo = tmp_path / "repo"
    folder = repo / ".github" / "workflows"
    folder.mkdir(parents=True)
    git(tmp_path, "init", "-q", str(repo))
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "workflows")
    return repo, git(repo, "rev-parse", "HEAD")


ODD_NAMES = ("deploy ci.yml", "café.yml")


def test_a_workflow_named_with_a_space_or_a_non_ascii_letter_is_required(tmp_path: Path) -> None:
    """git ls-tree splits on whitespace and C-quotes non-ASCII names unless it writes NUL
    terminated names, so both files would vanish from the required set."""
    deploy = ONE_JOB.replace("name: CI", "name: Deploy")
    cafe = ONE_JOB.replace("name: CI", "name: Cafe")
    repo, sha = committed(tmp_path, {"ci.yml": ONE_JOB, ODD_NAMES[0]: deploy, ODD_NAMES[1]: cafe})
    found = mg.workflows_at(sha, repo)
    assert [w.file for w in found] == ["ci.yml", *sorted(ODD_NAMES)]
    assert all(w.runs_on_push_to("main") for w in found)
    pieces = [ran(w, 1 + n) for n, w in enumerate(found)]
    assert judge(found, *pieces) == []
    for n, name in enumerate(found[1:], start=1):
        red = [ran(w, 1 + i) for i, w in enumerate(found)]
        red[n][1][0]["conclusion"] = "failure"
        problems = judge(found, *red)
        assert f"push run {1 + n} job checks: completed/failure" in problems, name.file
        assert judge(found, *[p for i, p in enumerate(pieces) if i != n]), name.file


def test_a_workflows_entry_that_is_not_a_file_stops_the_verdict(tmp_path: Path) -> None:
    repo, _ = committed(tmp_path, {"ci.yml": ONE_JOB})
    nested = repo / ".github" / "workflows" / "nested.yml"
    nested.mkdir()
    (nested / "inner.yml").write_text(ONE_JOB, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "nested")
    with pytest.raises(ValueError, match=r"nested\.yml isn't a file"):
        mg.workflows_at(git(repo, "rev-parse", "HEAD"), repo)
