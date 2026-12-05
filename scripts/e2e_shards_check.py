"""Check, from the run's own job list, that every browser-suite shard ran its tests and passed.

public.yml's e2e check needs the shard jobs and reads their combined result too. This reads each
shard on its own, so a shard that was cancelled, skipped, left out of the matrix, or that passed
without running its suite step can't let the check pass.

    gh api "repos/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID/jobs?filter=latest&per_page=100" \
      > jobs.json
    python3 -I scripts/e2e_shards_check.py jobs.json 4
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

SHARD = re.compile(r"^e2e shard (\d+) of (\d+)$")


def problems(listing: dict[str, Any], count: int) -> list[str]:
    """What is wrong with the shards in a run's job list, or nothing when each of the `count`
    shards appears once, passed, and ran its browser suite step to success."""
    if count < 1:
        return [f"shard count {count}: nothing to check"]
    jobs: list[dict[str, Any]] = listing.get("jobs") or []
    found: list[str] = []
    if not isinstance(listing.get("total_count"), int):
        found.append("the job list has no total_count, so it can't be shown complete")
    elif listing["total_count"] > len(jobs):
        found.append(f"the job list holds {len(jobs)} of {listing['total_count']} jobs")
    by_name: dict[str, list[dict[str, Any]]] = {}
    for job in jobs:
        name = str(job.get("name", ""))
        match = SHARD.match(name)
        if not match:
            continue
        shard, of = int(match[1]), int(match[2])
        if of != count or not 1 <= shard <= count:
            found.append(f"unexpected shard job {name!r}")
        by_name.setdefault(name, []).append(job)
    for shard in range(1, count + 1):
        name = f"e2e shard {shard} of {count}"
        listed = by_name.get(name, [])
        if len(listed) != 1:
            found.append(f"{name}: {len(listed)} jobs, want 1")
            continue
        job = listed[0]
        if job.get("conclusion") != "success":
            found.append(f"{name}: {job.get('status')}/{job.get('conclusion')}")
            continue
        step = f"Browser suite (shard {shard} of {count})"
        steps = [s for s in job.get("steps") or [] if s.get("name") == step]
        if len(steps) != 1 or steps[0].get("conclusion") != "success":
            state = [s.get("conclusion") for s in steps]
            found.append(f"{name}: step {step!r} {state or 'missing'}")
    return found


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: e2e_shards_check.py JOBS_JSON SHARD_COUNT", file=sys.stderr)
        return 2
    listing = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    count = int(argv[2])
    found = problems(listing, count)
    for problem in found:
        print(f"FAIL {problem}")
    if not found:
        print(f"All {count} shards ran their browser suite and passed.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
