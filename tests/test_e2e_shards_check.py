"""scripts/e2e_shards_check.py: public.yml's e2e check passes only when the run's own job list shows
every shard once, passed, with its browser suite step passed."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "e2e_shards_check.py"
spec = importlib.util.spec_from_file_location("e2e_shards_check", SCRIPT)
assert spec and spec.loader
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def shard(
    n: int, of: int = 4, conclusion: str = "success", step: str | None = "success"
) -> dict[str, Any]:
    steps = [{"name": "Build", "conclusion": "success"}]
    if step is not None:
        steps.append({"name": f"Browser suite (shard {n} of {of})", "conclusion": step})
    return {
        "name": f"e2e shard {n} of {of}",
        "status": "completed",
        "conclusion": conclusion,
        "steps": steps,
    }


def listing(*jobs: dict[str, Any], total: int | None = None) -> dict[str, Any]:
    others = [
        {"name": "judge path (no uv)", "conclusion": "success", "steps": []},
        {"name": "e2e", "status": "in_progress", "conclusion": None, "steps": []},
    ]
    all_jobs = [*jobs, *others]
    return {"total_count": len(all_jobs) if total is None else total, "jobs": all_jobs}


GREEN = [shard(n) for n in (1, 2, 3, 4)]


def test_four_passed_shards_that_ran_their_suite_pass() -> None:
    assert check.problems(listing(*GREEN), 4) == []


def test_a_cancelled_failed_or_skipped_shard_fails() -> None:
    for conclusion in ("cancelled", "failure", "skipped", None):
        jobs = [*GREEN[:3], shard(4, conclusion=conclusion)]  # type: ignore[arg-type]
        assert check.problems(listing(*jobs), 4) == [f"e2e shard 4 of 4: completed/{conclusion}"]


def test_a_shard_left_out_or_listed_twice_fails() -> None:
    assert check.problems(listing(*GREEN[:3]), 4) == ["e2e shard 4 of 4: 0 jobs, want 1"]
    assert check.problems(listing(*GREEN, shard(2)), 4) == ["e2e shard 2 of 4: 2 jobs, want 1"]


def test_a_shard_that_passed_without_running_its_suite_fails() -> None:
    skipped = check.problems(listing(*GREEN[:3], shard(4, step="skipped")), 4)
    assert skipped == ["e2e shard 4 of 4: step 'Browser suite (shard 4 of 4)' ['skipped']"]
    missing = check.problems(listing(*GREEN[:3], shard(4, step=None)), 4)
    assert missing == ["e2e shard 4 of 4: step 'Browser suite (shard 4 of 4)' missing"]


def test_shards_of_another_count_or_a_truncated_list_fail() -> None:
    assert check.problems(listing(*GREEN, shard(5)), 4) == [
        "unexpected shard job 'e2e shard 5 of 4'"
    ]
    three = [shard(n, of=3) for n in (1, 2, 3)]
    found = check.problems(listing(*three), 4)
    assert "unexpected shard job 'e2e shard 1 of 3'" in found
    assert "e2e shard 4 of 4: 0 jobs, want 1" in found
    assert check.problems(listing(*GREEN, total=200), 4) == ["the job list holds 6 of 200 jobs"]
    assert check.problems(listing(*GREEN), 0) == ["shard count 0: nothing to check"]
    untotalled = {"jobs": listing(*GREEN)["jobs"]}
    assert check.problems(untotalled, 4) == [
        "the job list has no total_count, so it can't be shown complete"
    ]


def test_the_script_exits_nonzero_on_a_problem_and_zero_when_green(tmp_path: Path) -> None:
    def run(data: dict[str, Any]) -> subprocess.CompletedProcess[str]:
        path = tmp_path / "jobs.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(path), "4"],
            capture_output=True,
            text=True,
            check=False,
        )

    green = run(listing(*GREEN))
    assert (
        green.returncode == 0 and "All 4 shards ran their browser suite and passed." in green.stdout
    )
    red = run(listing(*GREEN[:3], shard(4, conclusion="cancelled")))
    assert red.returncode == 1 and "FAIL e2e shard 4 of 4: completed/cancelled" in red.stdout
