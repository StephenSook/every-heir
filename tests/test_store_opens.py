"""scripts/store_opens.py: the committed store opens read-only on Relate 1.5.0 with no
environment variable, keeps its SHA-256, matches the manifest, and returns the owners the
export expects. Every failure exits 1 with a reason."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from everyheir import store
from everyheir.families import load_family
from everyheir.rules import REPO_ROOT, load_rules

SCRIPT = REPO_ROOT / "scripts" / "store_opens.py"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "RELATE_PREVIEW": "ontology"}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )


def test_the_committed_store_opens_and_returns_the_export_rows() -> None:
    result = run("data/every-heir.rl")
    assert result.returncode == 0, result.stdout + result.stderr
    out = result.stdout
    digest = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    assert f"sha256 {digest}" in out and "matches data/MANIFEST.sha256" in out
    assert "Relate 1.5.0, opened read-only with no RELATE_PREVIEW" in out
    assert "owners equal data/export/reed-v-norman.json on 2 dates" in out
    assert "as of 1920-12-31" in out
    for line in ("jc-reed", "5/8", "jb-norman", "dj-norman", "1/40"):
        assert line in out, line
    assert "Not legal advice." in out


def test_the_script_accepts_an_explicit_relate_version() -> None:
    wrong = run("data/every-heir.rl", "--relate-version", "9.9.9")
    assert wrong.returncode == 1, wrong.stdout + wrong.stderr
    assert "reports Relate 1.5.0, not 9.9.9" in wrong.stdout

    matching = run("data/every-heir.rl", "--relate-version", "1.5.0")
    assert matching.returncode == 0, matching.stdout + matching.stderr


def test_a_hash_the_manifest_does_not_list_fails(tmp_path: Path) -> None:
    copy = tmp_path / "every-heir.rl"
    shutil.copyfile(store.STORE, copy)
    result = run(str(copy), "--sha256", "0" * 64)
    assert result.returncode == 1
    assert "does not match the expected sha256" in result.stdout


def test_a_store_with_other_owners_fails(tmp_path: Path) -> None:
    raw = json.loads(json.dumps(load_family(REPO_ROOT / "families" / f"{store.BUNDLED}.json")))
    raw["holdings"][0]["share"] = [1, 2]
    stale = tmp_path / "stale.rl"
    store.build(raw, load_rules(), stale)
    digest = hashlib.sha256(stale.read_bytes()).hexdigest()
    result = run(str(stale), "--sha256", digest)
    assert result.returncode == 1
    assert "holds other owners" in result.stdout


def test_a_missing_store_fails_with_a_reason(tmp_path: Path) -> None:
    result = run(str(tmp_path / "nothing.rl"))
    assert result.returncode == 1
    assert "nothing.rl does not exist" in result.stdout
    assert "Traceback" not in result.stderr


def test_the_script_opens_with_relate_preview_removed() -> None:
    """Relate refuses an unknown RELATE_PREVIEW value, so the open passes only if the script
    removed the variable before Relate read it."""
    env = {**os.environ, "RELATE_PREVIEW": "not-a-feature"}
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "data/every-heir.rl"],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "opened read-only with no RELATE_PREVIEW" in result.stdout
