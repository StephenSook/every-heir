"""RUN_INPUTS names what a model-test run reads, and it's derived, not remembered: a fresh
interpreter traces every repository file a run opens (tests/trace/run_reads.py). The list must
cover each one, and each entry must be read. The lockfiles are in it too: uv reads them to
install the run's packages before Python starts."""

from __future__ import annotations

import json
import subprocess
import sys
from functools import cache

from everyheir.modeltest import records
from everyheir.rules import REPO_ROOT

TRACE = REPO_ROOT / "tests" / "trace" / "run_reads.py"
# Read by uv to install the run's dependencies, before Python starts.
INSTALL = {"pyproject.toml", "uv.lock"}


@cache
def opened() -> tuple[str, ...]:
    run = subprocess.run(
        [sys.executable, str(TRACE), str(REPO_ROOT)],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=600,
    )  # fmt: skip
    assert run.returncode == 0, run.stderr[-2000:]
    found: list[str] = json.loads(run.stdout.strip().splitlines()[-1])
    return tuple(found)


def covers(entry: str, path: str) -> bool:
    return path == entry or path.startswith(f"{entry}/")


def registered(path: str) -> bool:
    return any(covers(w, path) for w in records.WATCHED)


def read_by_the_run() -> list[str]:
    """What the run opens, less the registered files (bound by the registration commit itself)
    and the installed packages in .venv (pinned by uv.lock)."""
    return [p for p in opened() if not registered(p) and not covers(".venv", p)]


def test_the_trace_sees_the_package_the_rules_and_the_families() -> None:
    tops = {p.split("/", 1)[0] for p in read_by_the_run()}
    assert {"src", "cypher", "rules", "families"} <= tops


def test_run_inputs_cover_every_file_a_run_opens() -> None:
    uncovered = [p for p in read_by_the_run() if not any(covers(i, p) for i in records.RUN_INPUTS)]
    assert uncovered == []


def test_every_run_input_is_read_by_the_run_or_installs_it() -> None:
    unread = [
        i
        for i in records.RUN_INPUTS
        if i not in INSTALL and not any(covers(i, p) for p in read_by_the_run())
    ]
    assert unread == []
    assert set(records.RUN_INPUTS) >= INSTALL
