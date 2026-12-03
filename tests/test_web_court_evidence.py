"""web/src/evidence/court.json is what web/scripts/court-evidence.py prints from today's committed
release check. Only a browser test compared them before, so a rule or engine change could leave
the court page showing an old result while every Python check passed."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_the_web_court_evidence_is_what_its_script_prints() -> None:
    done = subprocess.run(
        [sys.executable, "-I", "web/scripts/court-evidence.py"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-400:]
    committed = (REPO_ROOT / "web/src/evidence/court.json").read_text(encoding="utf-8")
    assert json.loads(done.stdout) == json.loads(committed)


def test_the_court_evidence_script_imports_this_checkouts_engine() -> None:
    """Through a shared virtual environment the script could import a sibling checkout's
    engine and Cypher. It puts this checkout's src first, so its engine is this one."""
    probe = (
        "import runpy, sys; runpy.run_path('web/scripts/court-evidence.py', run_name='probe');"
        " import everyheir; print(everyheir.__file__)"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", probe],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr[-400:]
    loaded = Path(done.stdout.strip()).resolve()
    assert loaded.is_relative_to((REPO_ROOT / "src").resolve()), loaded
