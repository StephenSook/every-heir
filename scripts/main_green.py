"""Is this commit green? Read GitHub's own record for the SHA, never a watch command's exit code.

The workflows read are ci.yml and, once it exists, e2e.yml, as they were committed at the SHA
being judged, never as the working tree has them: a tree that has since gained a job would
otherwise judge an older commit on the wrong floor. Each one that runs on push is required.
One that does not (e2e.yml while the repo is private runs on workflow_dispatch and labelled
PRs) is printed as a note, and its jobs are checked by name on that SHA.

Green means all of these, for the exact SHA and for each required workflow:
- a push-event run of it exists for the SHA on the named branch (main by default), so a green
  feature-branch run never stands in for main (blank is not green: nothing ran);
- that run completed with "success", and holds every job its file defines, each a success;
- the number of its check-runs is at least the floor (one per job per run counted);
- every one of those check-runs completed with conclusion "success".

Check-runs from other workflows (a cron probe, a monitor) are ignored, so a scheduled failure
never hides or fakes the code's verdict.

    uv run python scripts/main_green.py <sha>            # floor = jobs in ci.yml, one run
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
# ci.yml must exist. e2e.yml joins when it is committed.
FILES = ("ci.yml", "e2e.yml")


@dataclass(frozen=True)
class Workflow:
    name: str
    jobs: list[str]
    on_push: bool
    file: str


def ci_job_names(workflow_text: str) -> list[str]:
    """The `name:` of each job under `jobs:` in a workflow file (two-space indented YAML)."""
    jobs_at = workflow_text.find("\njobs:\n")
    if jobs_at < 0:
        raise ValueError("no jobs: block")
    names: list[str] = []
    current_job = False
    for line in workflow_text[jobs_at + 7 :].splitlines():
        if re.match(r"^  [A-Za-z0-9_-]+:\s*$", line):
            current_job = True
            continue
        match = re.match(r"^    name:\s*(.+?)\s*$", line)
        if current_job and match:
            names.append(match.group(1).strip("\"'"))
            current_job = False
    if not names:
        raise ValueError("no job names found")
    return names


def _on_push(workflow_text: str) -> bool:
    """Whether the workflow's top-level `on:` includes push, in block or inline form."""
    inline = re.search(r"^on:[ \t]*(\S.*?)\s*$", workflow_text, re.M)
    if inline:
        return bool(re.search(r"(^|[\[,\s])push([\],\s]|$)", inline.group(1)))
    block = re.search(r"^on:\s*\n((?:[ \t]+.*\n|\s*\n)*)", workflow_text, re.M)
    return bool(block and re.search(r"^  push:", block.group(1), re.M))


def workflow_info(workflow_text: str, file: str) -> Workflow:
    """A workflow file's top-level name, its job names, and whether it runs on push."""
    name = re.search(r"^name:\s*(.+?)\s*$", workflow_text, re.M)
    if not name:
        raise ValueError(f"{file}: no top-level name")
    jobs = ci_job_names(workflow_text)
    return Workflow(name.group(1).strip("\"'"), jobs, _on_push(workflow_text), file)


def workflows(folder: Path = WORKFLOWS) -> list[Workflow]:
    """The workflows the verdict reads, in FILES order. ci.yml must exist."""
    found = []
    for file in FILES:
        path = folder / file
        if path.is_file() or file == FILES[0]:
            found.append(workflow_info(path.read_text(encoding="utf-8"), file))
    return found


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def workflows_at(sha: str, repo: Path = ROOT) -> list[Workflow]:
    """The workflows as committed at `sha`, in FILES order. ci.yml must exist there. A SHA
    git can't read is an error, never an empty list."""
    listed = _git(repo, "ls-tree", "--name-only", f"{sha}:.github/workflows")
    if listed.returncode != 0:
        if _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            raise ValueError(f"can't read commit {sha}: {listed.stderr.strip()}")
        raise ValueError(f"{sha[:12]} has no .github/workflows/{FILES[0]}")
    present = set(listed.stdout.split())
    found = []
    for file in FILES:
        if file not in present:
            if file == FILES[0]:
                raise ValueError(f"{sha[:12]} has no .github/workflows/{file}")
            continue
        # An unreadable or empty file fails in workflow_info: it has no top-level name.
        found.append(
            workflow_info(_git(repo, "show", f"{sha}:.github/workflows/{file}").stdout, file)
        )
    return found


def notes(found: list[Workflow]) -> list[str]:
    return [
        f"{w.name} ({w.file}) does not run on push: check {', '.join(w.jobs)} on this SHA by name"
        for w in found
        if not w.on_push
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
        if w.on_push:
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
    required = [w for w in found if w.on_push]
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
    for line in notes(found):
        print(f"  NOTE: {line}")
    for line in problems:
        print(f"  NOT GREEN: {line}")
    if not problems:
        print("  GREEN")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
