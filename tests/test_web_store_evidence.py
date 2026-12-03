"""The web build refuses to start when web/src/evidence/store.json doesn't match the committed
store, and CI's Python job never builds the web app. So the Python suite checks the same pins
here, and a store change can't pass locally and fail only in the web job."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

# This checkout, from the test's own path, not wherever the installed package points.
REPO_ROOT = Path(__file__).resolve().parents[1]


def test_the_web_store_evidence_matches_the_committed_store() -> None:
    evidence = json.loads((REPO_ROOT / "web/src/evidence/store.json").read_text(encoding="utf-8"))
    store = REPO_ROOT / "data/every-heir.rl"
    lines = (REPO_ROOT / "data/MANIFEST.sha256").read_text(encoding="utf-8").splitlines()
    pins = {path: digest for digest, path in (line.split("  ", 1) for line in lines if line)}
    assert evidence["sha256"] == hashlib.sha256(store.read_bytes()).hexdigest()
    assert evidence["sha256"] == pins["data/every-heir.rl"]


def test_the_web_store_evidence_is_what_its_script_prints() -> None:
    done = subprocess.run(
        [sys.executable, "-I", "web/scripts/store-evidence.py"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr[-400:]
    committed = (REPO_ROOT / "web/src/evidence/store.json").read_text(encoding="utf-8")
    assert json.loads(done.stdout) == json.loads(committed)
