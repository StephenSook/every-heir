"""Is this commit green? Read GitHub's own record for the SHA, never a watch command's exit code.

The workflows read are every file in .github/workflows as it was committed at the SHA being
judged, never as the working tree has them: a tree that has since gained a job would otherwise
judge an older commit on the wrong floor. ci.yml must be there. Each workflow whose push trigger
covers the branch (main by default) is required, so a red Public run can't hide behind a green
CI. One that doesn't run on that push (a schedule, a dispatch, a push filtered to other branches)
is printed as a note and not required.

Each job counts once, under the name GitHub gives its check-run: its `name:`, or its id when it
has none. A matrix job counts once per combination of its listed values, with the values put
into the name where it says `${{ matrix.<key> }}` and added in parentheses where it doesn't. A
matrix built with include, exclude or an expression, or a push filtered by path, can't be counted
from the file, so it stops the verdict rather than guessing a floor.

Green means all of these, for the exact SHA and for each required workflow:
- a push-event run of it exists for the SHA on the named branch (main by default), so a green
  feature-branch run never stands in for main (blank is not green: nothing ran);
- that run completed with "success", and holds every job its file defines, each a success;
- the number of its check-runs is at least the floor (one per job per run counted);
- every one of those check-runs completed with conclusion "success".

Check-runs from other workflows (a cron probe, a monitor) are ignored, so a scheduled failure
never hides or fakes the code's verdict.

    uv run python scripts/main_green.py <sha>            # every push workflow's jobs, one run
    uv run python scripts/main_green.py <sha> --runs 2   # PR run plus push run on the same SHA
    uv run python scripts/main_green.py <sha> --branch lane/engine-slice1   # a lane branch
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = "StephenSook/every-heir"
ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
WORKFLOW = WORKFLOWS / "ci.yml"
WORKFLOW_NAME = "CI"
# ci.yml must exist, and it is read first. Every other workflow file joins after it.
FIRST = "ci.yml"
SUFFIXES = (".yml", ".yaml")
MATRIX_REF = re.compile(r"\$\{\{\s*matrix\.([A-Za-z0-9_-]+)\s*\}\}")


@dataclass(frozen=True)
class Workflow:
    name: str
    jobs: list[str]
    on_push: bool
    file: str
    # The push trigger's branch filters. None means every branch; an empty tuple, no branch.
    branches: tuple[str, ...] | None = None
    branches_ignore: tuple[str, ...] = ()

    def runs_on_push_to(self, branch: str) -> bool:
        """Whether a push to `branch` starts this workflow."""
        if not self.on_push:
            return False
        if self.branches is not None and not any(_glob(p, branch) for p in self.branches):
            return False
        return not any(_glob(p, branch) for p in self.branches_ignore)


def _glob(pattern: str, branch: str) -> bool:
    """GitHub's branch filter match: `*` stops at a slash and `**` doesn't. Any other pattern
    character can't be matched here, so it stops the verdict."""
    if re.search(r"[?+\[\]!]", pattern):
        raise ValueError(f"can't match the branch filter {pattern!r}")
    parts = (re.escape(p).replace(r"\*", "[^/]*") for p in pattern.split("**"))
    return re.fullmatch(".*".join(parts), branch) is not None


def _block(lines: list[str], start: int, indent: int) -> list[str]:
    """The lines after lines[start] that sit deeper than `indent` spaces (blank lines too)."""
    out = []
    for line in lines[start + 1 :]:
        if line.strip() and len(line) - len(line.lstrip(" ")) <= indent:
            break
        out.append(line)
    return out


def _values(lines: list[str], at: int, indent: int) -> list[str]:
    """A list written inline (`key: [a, b]`) or as `- a` lines under the key."""
    rest = lines[at].split(":", 1)[1].strip()
    if rest.startswith("["):
        if not rest.endswith("]"):
            raise ValueError(f"can't read the list {rest!r}")
        items = [v.strip() for v in rest[1:-1].split(",") if v.strip()]
    elif rest:
        raise ValueError(f"can't count a list written as {rest!r}")
    else:
        items = [
            line.strip()[1:].strip()
            for line in _block(lines, at, indent)
            if line.strip().startswith("-")
        ]
    return [v.strip("\"'") for v in items]


def _matrix(job: list[str]) -> list[dict[str, str]]:
    """Every combination of a job's matrix values, in GitHub's order; [{}] without a matrix."""
    at = next((i for i, line in enumerate(job) if re.match(r"^      matrix:", line)), None)
    if at is None:
        return [{}]
    if job[at].split(":", 1)[1].strip():
        raise ValueError("can't count a matrix built with an expression")
    axes: list[tuple[str, list[str]]] = []
    body = _block(job, at, 6)
    for i, line in enumerate(body):
        key = re.match(r"^        ([A-Za-z0-9_-]+):", line)
        if not key:
            continue
        if key.group(1) in ("include", "exclude"):
            raise ValueError(f"can't count a matrix built with {key.group(1)}")
        if "${{" in line:
            raise ValueError("can't count a matrix built with an expression")
        values = _values(body, i, 8)
        if not values:
            raise ValueError(f"can't count the matrix key {key.group(1)} with no values")
        axes.append((key.group(1), values))
    combos: list[dict[str, str]] = [{}]
    for axis, choices in axes:
        combos = [c | {axis: v} for c in combos for v in choices]
    return combos


def ci_job_names(workflow_text: str) -> list[str]:
    """The check-run name of each job under `jobs:` (two-space indented YAML), once per matrix
    combination: its `name:` with the matrix values filled in, or its id when it has no name."""
    jobs_at = workflow_text.find("\njobs:\n")
    if jobs_at < 0:
        raise ValueError("no jobs: block")
    lines = workflow_text[jobs_at + 7 :].splitlines()
    names: list[str] = []
    for i, line in enumerate(lines):
        job_id = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if not job_id:
            continue
        job = _block(lines, i, 2)
        named = next((m for m in (re.match(r"^    name:\s*(.+?)\s*$", j) for j in job) if m), None)
        base = named.group(1).strip("\"'") if named else job_id.group(1)
        if "${{" in MATRIX_REF.sub("", base):
            raise ValueError(f"can't count the job name {base!r}")
        for combo in _matrix(job):
            if not combo:
                names.append(base)
            elif MATRIX_REF.search(base):
                names.append(MATRIX_REF.sub(lambda m, c=combo: c[m.group(1)], base))
            else:
                names.append(f"{base} ({', '.join(combo.values())})")
    if not names:
        raise ValueError("no jobs found")
    return names


def _on_block(workflow_text: str) -> str | None:
    block = re.search(r"^on:\s*\n((?:[ \t]+.*\n|\s*\n)*)", workflow_text, re.M)
    return block.group(1) if block else None


def _on_push(workflow_text: str) -> bool:
    """Whether the workflow's top-level `on:` includes push, in block or inline form."""
    inline = re.search(r"^on:[ \t]*(\S.*?)\s*$", workflow_text, re.M)
    if inline:
        return bool(re.search(r"(^|[\[,\s])push([\],\s]|$)", inline.group(1)))
    block = _on_block(workflow_text)
    return bool(block and re.search(r"^  push:", block, re.M))


def _push_filters(workflow_text: str) -> tuple[tuple[str, ...] | None, tuple[str, ...]]:
    """The push trigger's branches and branches-ignore. Only tags, or a path filter, can't be
    a branch push GitHub always runs, so tags-only matches no branch and paths stop the verdict."""
    block = _on_block(workflow_text)
    if block is None:
        return None, ()
    lines = block.splitlines()
    at = next((i for i, line in enumerate(lines) if re.match(r"^  push:", line)), None)
    if at is None:
        return None, ()
    push = _block(lines, at, 2)
    keys = {
        m.group(1): i for i, line in enumerate(push) if (m := re.match(r"^    ([A-Za-z-]+):", line))
    }
    if "paths" in keys or "paths-ignore" in keys:
        raise ValueError("can't tell from the file whether a push filtered by paths runs")
    branches = tuple(_values(push, keys["branches"], 4)) if "branches" in keys else None
    ignore = tuple(_values(push, keys["branches-ignore"], 4)) if "branches-ignore" in keys else ()
    if branches is None and not ignore and ("tags" in keys or "tags-ignore" in keys):
        branches = ()
    return branches, ignore


def workflow_info(workflow_text: str, file: str) -> Workflow:
    """A workflow file's top-level name, its jobs, and which pushes start it."""
    name = re.search(r"^name:\s*(.+?)\s*$", workflow_text, re.M)
    if not name:
        raise ValueError(f"{file}: no top-level name")
    try:
        jobs = ci_job_names(workflow_text)
        branches, ignore = _push_filters(workflow_text)
    except ValueError as error:
        raise ValueError(f"{file}: {error}") from error
    on_push = _on_push(workflow_text)
    return Workflow(name.group(1).strip("\"'"), jobs, on_push, file, branches, ignore)


def _ordered(files: list[str]) -> list[str]:
    """ci.yml first, then every other workflow file by name."""
    rest = sorted(f for f in files if f.endswith(SUFFIXES) and f != FIRST)
    return [FIRST, *rest] if FIRST in files else rest


def workflows(folder: Path = WORKFLOWS) -> list[Workflow]:
    """The workflows in a folder, ci.yml first. ci.yml must exist."""
    files = _ordered([p.name for p in folder.iterdir() if p.is_file()])
    if not files or files[0] != FIRST:
        raise ValueError(f"{folder} has no {FIRST}")
    return [workflow_info((folder / f).read_text(encoding="utf-8"), f) for f in files]


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def workflows_at(sha: str, repo: Path = ROOT) -> list[Workflow]:
    """The workflows as committed at `sha`, ci.yml first. ci.yml must exist there. A SHA git
    can't read is an error, never an empty list."""
    listed = _git(repo, "ls-tree", "--name-only", f"{sha}:.github/workflows")
    if listed.returncode != 0:
        if _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            raise ValueError(f"can't read commit {sha}: {listed.stderr.strip()}")
        raise ValueError(f"{sha[:12]} has no .github/workflows/{FIRST}")
    files = _ordered(listed.stdout.split())
    if not files or files[0] != FIRST:
        raise ValueError(f"{sha[:12]} has no .github/workflows/{FIRST}")
    # An unreadable or empty file fails in workflow_info: it has no top-level name.
    return [
        workflow_info(_git(repo, "show", f"{sha}:.github/workflows/{f}").stdout, f) for f in files
    ]


def notes(found: list[Workflow], branch: str = "main") -> list[str]:
    return [
        f"{w.name} ({w.file}) doesn't run on push to {branch}: not required"
        for w in found
        if not w.runs_on_push_to(branch)
    ]


def verdict_all(
    check_runs: list[dict[str, Any]],
    workflow_runs: list[dict[str, Any]],
    found: list[Workflow],
    runs: int,
    branch: str,
    run_jobs: dict[int, list[dict[str, Any]]],
) -> list[str]:
    """Problems across every workflow that runs on push. An empty list means green."""
    problems: list[str] = []
    for w in found:
        if w.runs_on_push_to(branch):
            problems += verdict(check_runs, workflow_runs, w.jobs, runs, branch, run_jobs, w.name)
    return problems


def verdict(
    check_runs: list[dict[str, Any]],
    workflow_runs: list[dict[str, Any]],
    jobs: list[str],
    runs: int,
    branch: str,
    run_jobs: dict[int, list[dict[str, Any]]],
    workflow: str = WORKFLOW_NAME,
) -> list[str]:
    """Problems with one workflow's record for the SHA. An empty list means green.

    run_jobs maps each push run's id to the jobs GitHub records for that run.
    """
    problems: list[str] = []
    pushes = [
        r
        for r in workflow_runs
        if r["event"] == "push" and r["name"] == workflow and r.get("head_branch") == branch
    ]
    if not pushes:
        problems.append(f"no push-event {workflow} run on {branch} exists for this SHA")
    for run in pushes:
        if run["status"] != "completed" or run["conclusion"] != "success":
            problems.append(f"push run {run['id']}: {run['status']}/{run['conclusion']}")
        recorded = {j["name"]: j for j in run_jobs.get(run["id"], [])}
        for name in jobs:
            job = recorded.get(name)
            if job is None:
                problems.append(f"push run {run['id']} has no job {name}")
            elif job["status"] != "completed" or job["conclusion"] != "success":
                problems.append(
                    f"push run {run['id']} job {name}: {job['status']}/{job['conclusion']}"
                )
    ours = [c for c in check_runs if c["name"] in jobs]
    floor = len(jobs) * runs
    if len(ours) < floor:
        problems.append(f"{len(ours)} {workflow} check-runs, floor is {floor}")
    for check in ours:
        if check["status"] != "completed" or check["conclusion"] != "success":
            problems.append(f"check {check['name']}: {check['status']}/{check['conclusion']}")
    return problems


RUN_URL = re.compile(r"/actions/runs/(\d+)(?:/|$)")


def run_ids(check_runs: list[dict[str, Any]]) -> list[int]:
    """The Actions run each check-run names in its details_url, once each, in order."""
    found = [RUN_URL.search(c.get("details_url") or "") for c in check_runs]
    return sorted({int(m.group(1)) for m in found if m})


def gh_json(path: str) -> Any:
    out = subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sha")
    parser.add_argument("--runs", type=int, default=1, help="CI runs expected on this SHA")
    parser.add_argument("--branch", default="main", help="the branch the push run must be on")
    args = parser.parse_args()
    sha = subprocess.run(
        ["git", "rev-parse", args.sha], check=True, capture_output=True, text=True
    ).stdout.strip()
    found = workflows_at(sha)
    required = [w for w in found if w.runs_on_push_to(args.branch)]
    checks = gh_json(f"repos/{REPO}/commits/{sha}/check-runs?per_page=100")["check_runs"]
    wf_runs = gh_json(f"repos/{REPO}/actions/runs?head_sha={sha}&per_page=100")["workflow_runs"]
    # That list can lag minutes behind a finished run. The check-runs name their runs, so each
    # one the list hasn't caught up with is fetched by id.
    listed = {r["id"] for r in wf_runs}
    wf_runs += [
        gh_json(f"repos/{REPO}/actions/runs/{i}") for i in run_ids(checks) if i not in listed
    ]
    run_jobs = {
        r["id"]: gh_json(f"repos/{REPO}/actions/runs/{r['id']}/jobs?per_page=100")["jobs"]
        for r in wf_runs
        if r["event"] == "push" and r["name"] in {w.name for w in required}
    }
    problems = verdict_all(checks, wf_runs, found, args.runs, args.branch, run_jobs)
    jobs = [j for w in required for j in w.jobs]
    ours = [c for c in checks if c["name"] in jobs]
    print(
        f"{sha[:12]}  on {args.branch}  check-runs {len(ours)} (floor {len(jobs) * args.runs},"
        f" from {', '.join(w.file for w in required)} at that SHA)"
    )
    for line in notes(found, args.branch):
        print(f"  NOTE: {line}")
    for line in problems:
        print(f"  NOT GREEN: {line}")
    if not problems:
        print("  GREEN")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
