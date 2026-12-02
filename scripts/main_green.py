"""Is this commit green? Read GitHub's own record for the SHA, never a watch command's exit code.

Green means all of these, for the exact SHA:
- a push-event run of the CI workflow exists for it on the named branch (main by default), so
  a green feature-branch run never stands in for main (blank is not green: nothing ran);
- that run completed with "success", and holds every job ci.yml defines, each a success;
- the number of CI check-runs is at least the floor (one per CI job per run counted);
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
from pathlib import Path
from typing import Any

REPO = "StephenSook/every-heir"
WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"
WORKFLOW_NAME = "CI"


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


def verdict(
    check_runs: list[dict[str, Any]],
    workflow_runs: list[dict[str, Any]],
    jobs: list[str],
    runs: int,
    branch: str,
    run_jobs: dict[int, list[dict[str, Any]]],
) -> list[str]:
    """Problems with the SHA's CI record. An empty list means green.

    run_jobs maps each push run's id to the jobs GitHub records for that run.
    """
    problems: list[str] = []
    pushes = [
        r
        for r in workflow_runs
        if r["event"] == "push" and r["name"] == WORKFLOW_NAME and r.get("head_branch") == branch
    ]
    if not pushes:
        problems.append(f"no push-event CI run on {branch} exists for this SHA")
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
        problems.append(f"{len(ours)} CI check-runs, floor is {floor}")
    for check in ours:
        if check["status"] != "completed" or check["conclusion"] != "success":
            problems.append(f"check {check['name']}: {check['status']}/{check['conclusion']}")
    return problems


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
    jobs = ci_job_names(WORKFLOW.read_text(encoding="utf-8"))
    checks = gh_json(f"repos/{REPO}/commits/{sha}/check-runs?per_page=100")["check_runs"]
    wf_runs = gh_json(f"repos/{REPO}/actions/runs?head_sha={sha}&per_page=100")["workflow_runs"]
    run_jobs = {
        r["id"]: gh_json(f"repos/{REPO}/actions/runs/{r['id']}/jobs?per_page=100")["jobs"]
        for r in wf_runs
        if r["event"] == "push" and r["name"] == WORKFLOW_NAME
    }
    problems = verdict(checks, wf_runs, jobs, args.runs, args.branch, run_jobs)
    ours = [c for c in checks if c["name"] in jobs]
    print(
        f"{sha[:12]}  on {args.branch}  CI check-runs {len(ours)} (floor {len(jobs) * args.runs})"
    )
    for line in problems:
        print(f"  NOT GREEN: {line}")
    if not problems:
        print("  GREEN")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
