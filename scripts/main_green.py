"""Is this commit green? Read GitHub's own record for the SHA, never a watch command's exit code.

The workflows read are every file in .github/workflows as it was committed at the SHA being
judged, parsed with yaml.safe_load, never as the working tree has them: a tree that has since
gained a job would otherwise judge an older commit on the wrong floor. ci.yml must be there.
Each workflow whose push trigger covers the branch (main by default) is required, so a red
Public run can't hide behind a green CI. One that doesn't run on that push (a schedule, a
dispatch, a push filtered to other branches) is printed as a note and not required. If no
workflow runs on that push, nothing proves the commit, and the verdict says so.

Each job counts once, under the name GitHub gives its check-run: its `name:`, or its id when it
has none. A matrix job counts once per combination of its listed values, with the values put
into the name where it says `${{ matrix.<key> }}` and added in parentheses where it doesn't.
What the file can't settle stops the verdict rather than guessing a floor: a matrix built with
include, exclude or an expression, a matrix value that is a list or a map, a job that calls a
reusable workflow, a push filtered by path, and a branch pattern this can't match.

A required workflow's runs are found by the workflow file's path, never by its display name,
so two files that share a name can't share a run. Green means all of these, for the exact SHA
and for each required workflow:
- a push-event run of that file exists for the SHA on the named branch, so a green
  feature-branch run never stands in for main (blank is not green: nothing ran);
- each such run completed with "success" and holds every job its file defines, each a success,
  read from the run's latest attempt;
- each of those jobs has its own check-run on the commit, joined by the check-run's id and
  counted once, each a success. A check-run of the same name from another workflow counts for
  nothing;
- at least --runs green push runs of the file exist for the SHA, each distinct (a lane
  branch's push run on the same SHA fills a second slot; a dispatch run never does).

Every list GitHub returns is read page by page to the end, and a page that can't be read, or
a count that doesn't add up, stops the verdict.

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
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO = "StephenSook/every-heir"
ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
# ci.yml must exist, and it is read first. Every other workflow file joins after it.
FIRST = "ci.yml"
SUFFIXES = (".yml", ".yaml")
MATRIX_REF = re.compile(r"\$\{\{\s*matrix\.([A-Za-z0-9_-]+)\s*\}\}")
PUSH_KEYS = {"branches", "branches-ignore", "tags", "tags-ignore", "paths", "paths-ignore"}
PER_PAGE = 100


@dataclass(frozen=True)
class Workflow:
    name: str
    jobs: list[str]
    on_push: bool
    file: str
    # The push trigger's branch filters. None means every branch; an empty tuple, no branch.
    branches: tuple[str, ...] | None = None
    branches_ignore: tuple[str, ...] = ()

    @property
    def path(self) -> str:
        return f".github/workflows/{self.file}"

    def runs_on_push_to(self, branch: str) -> bool:
        """Whether a push to `branch` starts this workflow."""
        if not self.on_push:
            return False
        if self.branches is not None and not any(_glob(p, branch) for p in self.branches):
            return False
        return not any(_glob(p, branch) for p in self.branches_ignore)


def _pattern(pattern: str) -> str:
    """A branch filter this can match: only `*` and `**` as wildcards. Any other pattern
    character (`?`, `+`, `[...]`, a leading `!`) stops the verdict."""
    if re.search(r"[?+\[\]!]", pattern):
        raise ValueError(f"can't match the branch filter {pattern!r}")
    return pattern


def _glob(pattern: str, branch: str) -> bool:
    """GitHub's branch filter match: `*` stops at a slash and `**` doesn't."""
    _pattern(pattern)
    parts = (re.escape(p).replace(r"\*", "[^/]*") for p in pattern.split("**"))
    return re.fullmatch(".*".join(parts), branch) is not None


def _load(text: str) -> dict[Any, Any]:
    doc = yaml.safe_load(text)
    if not isinstance(doc, dict):
        raise ValueError("the file isn't a YAML map")
    return doc


def _triggers(doc: dict[Any, Any]) -> Any:
    """The `on:` value. YAML 1.1 reads a bare `on` key as true, so both spellings count, and a
    file with neither, or with both, stops the verdict."""
    keys = [k for k in ("on", True) if k in doc]
    if len(keys) != 1:
        raise ValueError("no single on: block" if keys else "no on: block")
    return doc[keys[0]]


def _names(value: Any, what: str) -> tuple[str, ...]:
    """A filter written as one string or a list of strings."""
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list) and value and all(isinstance(v, str) for v in value):
        return tuple(value)
    raise ValueError(f"can't read the {what} filter {value!r}")


def _push(on: Any) -> tuple[bool, tuple[str, ...] | None, tuple[str, ...]]:
    """Whether the file runs on push, and the push trigger's branches and branches-ignore. A
    tags-only push matches no branch. A paths filter can't be judged from the file."""
    if isinstance(on, str):
        return on == "push", None, ()
    if isinstance(on, list):
        if not all(isinstance(e, str) for e in on):
            raise ValueError(f"can't read the on: list {on!r}")
        return "push" in on, None, ()
    if not isinstance(on, dict):
        raise ValueError(f"can't read the on: block {on!r}")
    if not all(isinstance(k, str) for k in on):
        raise ValueError(f"can't read the on: keys {list(on)!r}")
    if "push" not in on:
        return False, None, ()
    push = on["push"]
    if push is None:
        return True, None, ()
    if not isinstance(push, dict):
        raise ValueError(f"can't read the push trigger {push!r}")
    unknown = set(push) - PUSH_KEYS
    if unknown:
        raise ValueError(f"can't read the push key {sorted(map(str, unknown))[0]}")
    if "paths" in push or "paths-ignore" in push:
        raise ValueError("can't tell from the file whether a push filtered by paths runs")
    if "branches" in push and "branches-ignore" in push:
        raise ValueError("a push can't have both branches and branches-ignore")
    branches = _names(push["branches"], "branches") if "branches" in push else None
    ignore = _names(push["branches-ignore"], "branches-ignore") if "branches-ignore" in push else ()
    for pattern in (*(branches or ()), *ignore):
        _pattern(pattern)
    if branches is None and not ignore and ("tags" in push or "tags-ignore" in push):
        branches = ()
    return True, branches, ignore


def _leg_value(value: Any) -> str:
    """A matrix value as GitHub writes it in a check-run name."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and "${{" not in value:
        return value
    raise ValueError(f"can't count a matrix value {value!r}")


def _legs(job: dict[Any, Any]) -> list[dict[str, str]]:
    """Every combination of a job's matrix values, in GitHub's order; [{}] without a matrix."""
    strategy = job.get("strategy")
    if strategy is None:
        return [{}]
    if not isinstance(strategy, dict):
        raise ValueError(f"can't read the strategy {strategy!r}")
    matrix = strategy.get("matrix")
    if matrix is None:
        return [{}]
    if isinstance(matrix, str):
        raise ValueError("can't count a matrix built with an expression")
    if not isinstance(matrix, dict) or not matrix:
        raise ValueError(f"can't count the matrix {matrix!r}")
    combos: list[dict[str, str]] = [{}]
    for key, values in matrix.items():
        if key in ("include", "exclude"):
            raise ValueError(f"can't count a matrix built with {key}")
        if not isinstance(key, str):
            raise ValueError(f"can't count the matrix key {key!r}")
        if not isinstance(values, list) or not values:
            raise ValueError(f"can't count the matrix key {key} with values {values!r}")
        choices = [_leg_value(v) for v in values]
        combos = [c | {key: v} for c in combos for v in choices]
    return combos


def _fill(name: str, combo: dict[str, str]) -> str:
    """A job name with each `${{ matrix.<key> }}` replaced by that leg's value."""

    def value(found: re.Match[str]) -> str:
        return combo[found.group(1)]

    return MATRIX_REF.sub(value, name)


def _job_names(doc: dict[Any, Any]) -> list[str]:
    jobs = doc.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        raise ValueError("no jobs found")
    names: list[str] = []
    for job_id, job in jobs.items():
        if not isinstance(job_id, str) or not isinstance(job, dict):
            raise ValueError(f"can't read the job {job_id!r}")
        if "uses" in job:
            raise ValueError(f"can't count the jobs of the reusable workflow job {job_id}")
        base = job.get("name", job_id)
        if not isinstance(base, str) or not base:
            raise ValueError(f"can't read the name of job {job_id}")
        if "${{" in MATRIX_REF.sub("", base):
            raise ValueError(f"can't count the job name {base!r}")
        for combo in _legs(job):
            if not combo:
                names.append(base)
                continue
            missing = sorted(set(MATRIX_REF.findall(base)) - set(combo))
            if missing:
                raise ValueError(f"job {job_id} names matrix.{missing[0]}, which it doesn't list")
            if MATRIX_REF.search(base):
                names.append(_fill(base, combo))
            else:
                names.append(f"{base} ({', '.join(combo.values())})")
    return names


def ci_job_names(workflow_text: str) -> list[str]:
    """The check-run name of each job in a workflow file, once per matrix combination: its
    `name:` with the matrix values filled in, or its id when it has no name."""
    return _job_names(_load(workflow_text))


def workflow_info(workflow_text: str, file: str) -> Workflow:
    """A workflow file's top-level name, its jobs, and which pushes start it."""
    try:
        doc = _load(workflow_text)
        name = doc.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("no top-level name")
        jobs = _job_names(doc)
        on_push, branches, ignore = _push(_triggers(doc))
    except (ValueError, yaml.YAMLError) as error:
        raise ValueError(f"{file}: {error}") from error
    return Workflow(name, jobs, on_push, file, branches, ignore)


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
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, encoding="utf-8", errors="strict"
    )


def workflows_at(sha: str, repo: Path = ROOT) -> list[Workflow]:
    """The workflows as committed at `sha`, ci.yml first. ci.yml must exist there. A SHA git
    can't read is an error, never an empty list."""
    # NUL-terminated entries, so a name with a space or a non-ASCII letter comes back whole
    # and unquoted, with each entry's mode and type.
    listed = _git(repo, "ls-tree", "-z", f"{sha}:.github/workflows")
    if listed.returncode != 0:
        if _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            raise ValueError(f"can't read commit {sha}: {listed.stderr.strip()}")
        raise ValueError(f"{sha[:12]} has no .github/workflows/{FIRST}")
    names = []
    for entry in (e for e in listed.stdout.split("\0") if e):
        meta, tab, name = entry.partition("\t")
        fields = meta.split(" ")
        if not tab or len(fields) != 3 or not name:
            raise ValueError(f"{sha[:12]}: can't read the .github/workflows entry {entry!r}")
        if not name.endswith(SUFFIXES):
            continue
        if fields[1] != "blob" or fields[0] not in ("100644", "100755"):
            raise ValueError(f"{sha[:12]}: .github/workflows/{name} isn't a file")
        names.append(name)
    files = _ordered(names)
    if not files or files[0] != FIRST:
        raise ValueError(f"{sha[:12]} has no .github/workflows/{FIRST}")
    found = []
    for f in files:
        shown = _git(repo, "show", f"{sha}:.github/workflows/{f}")
        if shown.returncode != 0:
            raise ValueError(f"can't read .github/workflows/{f} at {sha[:12]}: {shown.stderr}")
        # An empty file fails in workflow_info: it isn't a YAML map.
        found.append(workflow_info(shown.stdout, f))
    return found


def notes(found: list[Workflow], branch: str = "main") -> list[str]:
    return [
        f"{w.name} ({w.file}) doesn't run on push to {branch}: not required"
        for w in found
        if not w.runs_on_push_to(branch)
    ]


def run_path(run: dict[str, Any]) -> str:
    """The workflow file a run came from, without any @ref GitHub adds."""
    return str(run.get("path") or "").split("@", 1)[0]


CHECK_RUN_URL = re.compile(r"/check-runs/(\d+)$")


def check_run_id(job: dict[str, Any]) -> int | None:
    """The id of the check-run GitHub made for a job, from the job's check_run_url."""
    found = CHECK_RUN_URL.search(str(job.get("check_run_url") or ""))
    return int(found.group(1)) if found else None


def _ok(record: dict[str, Any]) -> bool:
    return record.get("status") == "completed" and record.get("conclusion") == "success"


def _run_problems(
    run: dict[str, Any],
    w: Workflow,
    jobs: list[dict[str, Any]] | None,
    checks: dict[int, dict[str, Any]],
) -> tuple[list[str], set[int]]:
    """What stops one push run counting, and the check-run ids of its expected jobs."""
    rid = run["id"]
    problems: list[str] = []
    if not _ok(run):
        problems.append(f"push run {rid}: {run.get('status')}/{run.get('conclusion')}")
    if jobs is None:
        return [*problems, f"push run {rid}: its jobs weren't read"], set()
    evidence: set[int] = set()
    for name, need in Counter(w.jobs).items():
        matching = [j for j in jobs if j.get("name") == name]
        if not matching:
            problems.append(f"push run {rid} has no job {name}")
        elif len(matching) < need:
            problems.append(f"push run {rid} has {len(matching)} jobs named {name}, needs {need}")
        for job in matching:
            if not _ok(job):
                problems.append(
                    f"push run {rid} job {name}: {job.get('status')}/{job.get('conclusion')}"
                )
            cid = check_run_id(job)
            if cid is None or (check := checks.get(cid)) is None:
                problems.append(f"push run {rid} job {name}: no check-run on this commit")
            elif not _ok(check):
                problems.append(f"check {name}: {check.get('status')}/{check.get('conclusion')}")
            elif cid in evidence:
                problems.append(f"push run {rid} job {name}: check-run {cid} counted twice")
            else:
                evidence.add(cid)
    return problems, evidence


def verdict(
    checks: dict[int, dict[str, Any]],
    workflow_runs: list[dict[str, Any]],
    w: Workflow,
    runs: int,
    branch: str,
    run_jobs: dict[int, list[dict[str, Any]]],
    sha: str,
) -> list[str]:
    """Problems with one workflow's record for the SHA. An empty list means green.

    checks maps each check-run id on the commit to its check-run. run_jobs maps each push run's
    id to the jobs GitHub records for its latest attempt.
    """
    pushes = {
        r["id"]: r
        for r in workflow_runs
        if run_path(r) == w.path and r.get("event") == "push" and r.get("head_sha") == sha
    }
    problems: list[str] = []
    if not any(r.get("head_branch") == branch for r in pushes.values()):
        problems.append(f"no push-event run of {w.file} on {branch} exists for this SHA")
    green, evidence = 0, set()
    for rid in sorted(pushes):
        run = pushes[rid]
        own, ids = _run_problems(run, w, run_jobs.get(rid), checks)
        if own:
            # A red run on another branch at the same SHA only fails to fill a slot.
            if run.get("head_branch") == branch:
                problems += own
            continue
        green += 1
        evidence |= ids
    if green < runs:
        problems.append(f"{green} green push runs of {w.file} for this SHA, need {runs}")
    floor = len(w.jobs) * runs
    if len(evidence) < floor:
        problems.append(f"{len(evidence)} {w.name} check-runs, floor is {floor}")
    return problems


def verdict_all(
    check_runs: list[dict[str, Any]],
    workflow_runs: list[dict[str, Any]],
    found: list[Workflow],
    runs: int,
    branch: str,
    run_jobs: dict[int, list[dict[str, Any]]],
    sha: str,
) -> list[str]:
    """Problems across every workflow that runs on push to the branch. Empty means green."""
    if runs < 1:
        raise ValueError(f"runs must be at least 1, not {runs}")
    required = [w for w in found if w.runs_on_push_to(branch)]
    if not required:
        return [f"no workflow runs on push to {branch}, so nothing proves this SHA"]
    checks: dict[int, dict[str, Any]] = {}
    for check in check_runs:
        if check["id"] in checks:
            return [f"check-run {check['id']} is listed twice"]
        checks[check["id"]] = check
    problems: list[str] = []
    for w in required:
        problems += verdict(checks, workflow_runs, w, runs, branch, run_jobs, sha)
    return problems


RUN_URL = re.compile(r"/actions/runs/(\d+)(?:/|$)")


def run_ids(check_runs: list[dict[str, Any]]) -> list[int]:
    """The Actions run each check-run names in its details_url, once each, in order."""
    found = [RUN_URL.search(c.get("details_url") or "") for c in check_runs]
    return sorted({int(m.group(1)) for m in found if m})


def gh_json(path: str) -> Any:
    out = subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def gh_pages(path: str, key: str) -> list[dict[str, Any]]:
    """Every record of a paged GitHub list, read to the end. A page without the list or the
    total, or a total the pages don't add up to, stops the verdict."""
    items: dict[int, dict[str, Any]] = {}
    joiner = "&" if "?" in path else "?"
    page = 1
    while True:
        data = gh_json(f"{path}{joiner}per_page={PER_PAGE}&page={page}")
        batch = data.get(key) if isinstance(data, dict) else None
        total = data.get("total_count") if isinstance(data, dict) else None
        if not isinstance(batch, list) or not isinstance(total, int):
            raise ValueError(f"can't read page {page} of {path}")
        before = len(items)
        for item in batch:
            items[item["id"]] = item
        # A page that adds nothing new ends the read, and the count check below decides.
        if len(items) >= total or len(items) == before:
            break
        page += 1
    if len(items) != total:
        raise ValueError(f"{path}: read {len(items)} of {total} {key}")
    return list(items.values())


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1, not {number}")
    return number


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sha")
    parser.add_argument("--runs", type=_positive, default=1, help="CI runs expected on this SHA")
    parser.add_argument("--branch", default="main", help="the branch the push run must be on")
    args = parser.parse_args()
    sha = subprocess.run(
        ["git", "rev-parse", args.sha], check=True, capture_output=True, text=True
    ).stdout.strip()
    try:
        found = workflows_at(sha)
        required = [w for w in found if w.runs_on_push_to(args.branch)]
        checks = gh_pages(f"repos/{REPO}/commits/{sha}/check-runs?filter=latest", "check_runs")
        wf_runs = gh_pages(f"repos/{REPO}/actions/runs?head_sha={sha}", "workflow_runs")
        # That list can lag minutes behind a finished run. The check-runs name their runs, so
        # each one the list hasn't caught up with is fetched by id.
        listed = {r["id"] for r in wf_runs}
        wf_runs += [
            gh_json(f"repos/{REPO}/actions/runs/{i}") for i in run_ids(checks) if i not in listed
        ]
        paths = {w.path for w in required}
        run_jobs = {
            r["id"]: gh_pages(f"repos/{REPO}/actions/runs/{r['id']}/jobs?filter=latest", "jobs")
            for r in wf_runs
            if r.get("event") == "push" and run_path(r) in paths
        }
        problems = verdict_all(checks, wf_runs, found, args.runs, args.branch, run_jobs, sha)
    except (ValueError, subprocess.CalledProcessError) as error:
        print(f"{sha[:12]}  on {args.branch}")
        print(f"  NOT GREEN: {error}")
        return 1
    floor = sum(len(w.jobs) for w in required) * args.runs
    print(
        f"{sha[:12]}  on {args.branch}  floor {floor} check-runs"
        f" (from {', '.join(w.file for w in required) or 'no workflow'} at that SHA)"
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
