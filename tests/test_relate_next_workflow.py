""".github/workflows/relate-next.yml tries the newest relate-db from PyPI without gating
anything: it runs daily and by hand only, retires at the submission deadline, may fail without
failing the run, keeps the pinned relate CLI, and runs the suite on the upgraded package rather
than letting uv sync it back to the lock."""

from __future__ import annotations

import re

from everyheir.rules import REPO_ROOT

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "relate-next.yml"


def text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def test_it_runs_daily_at_an_offset_minute_and_by_hand_only() -> None:
    triggers = re.search(r"(?ms)^on:\n(.*?)(?=^\S|\Z)", text())
    assert triggers is not None
    assert sorted(re.findall(r"(?m)^  (\S+):", triggers[1])) == ["schedule", "workflow_dispatch"]
    (minute,) = re.findall(r'(?m)^    - cron: "([0-9]{1,2}) [0-9]{1,2} \* \* \*"$', triggers[1])
    assert int(minute) not in (0, 30)


def test_it_never_gates_and_retires_at_the_deadline() -> None:
    """The retire step itself is tested in tests/test_canary_retire.py."""
    workflow = text()
    assert "    continue-on-error: true\n" in workflow
    assert "cutoff=2026-12-12T02:00:00Z" in workflow
    steps = re.findall(r"(?m)^      - (?:name|uses): .*$", workflow)
    gated = re.findall(r"(?m)^        if: steps\.retire\.outputs\.retired == 'false'$", workflow)
    assert len(gated) == len(steps) - 1


def test_it_upgrades_relate_db_over_the_lock_and_keeps_the_pinned_cli() -> None:
    workflow = text()
    assert workflow.index("uv sync --frozen") < workflow.index("uv pip install --upgrade relate-db")
    assert 'bash scripts/install-relate.sh "$RUNNER_TEMP/relate-bin"' in workflow
    assert "relate_version_assert" not in workflow.split("\non:\n", 1)[1]
    assert "uv run" not in workflow.split("\njobs:\n", 1)[1]
    assert ".venv/bin/python -m pytest -q -n auto -p no:cacheprovider" in workflow


def test_it_opens_every_committed_store() -> None:
    workflow = text()
    assert "for store in data/*.rl; do" in workflow
    assert "relate.Database(sys.argv[1], read_only=True)" in workflow
    assert "scripts/store_opens.py data/every-heir.rl --relate-version" in workflow
