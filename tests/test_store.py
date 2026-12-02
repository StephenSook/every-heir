"""data/every-heir.rl: the committed store, Reed v. Norman settled in release mode, with the
ontology in-band. data/MANIFEST.sha256 pins it as built, with every export and the rules."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
import relate

from everyheir import store
from everyheir.engine import Graph
from everyheir.families import load_family
from everyheir.rules import REPO_ROOT, load_rules

STORE = REPO_ROOT / "data" / "every-heir.rl"
MANIFEST = REPO_ROOT / "data" / "MANIFEST.sha256"
REED = load_family(REPO_ROOT / "families" / "reed-v-norman.json")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_store_is_one_rl_file_holding_the_bundled_family() -> None:
    assert store.STORE == STORE and STORE.is_file()
    assert store.BUNDLED == "reed-v-norman"


def test_store_read_only_refuses_write() -> None:
    db = relate.Database(str(STORE), read_only=True)
    try:
        with pytest.raises(relate.RelateNativeError):
            db.execute("CREATE (:Person {id: 'z', name: 'someone'})")
    finally:
        db.close()


def test_read_only_open_keeps_sha256() -> None:
    before = sha256(STORE)
    graph = Graph.open(STORE)
    try:
        assert graph.holdings("reed-premises", date(1920, 12, 31)).owners
    finally:
        graph.close()
    assert sha256(STORE) == before


def test_the_store_opens_with_the_ontology_and_no_environment_variable() -> None:
    script = (
        "import relate, sys\n"
        "db = relate.Database(sys.argv[1], read_only=True)\n"
        "print(db.execute('CALL db.ontology.get()').data[0]['ontology'].count('id: every-heir'))\n"
        "print(db.execute('SHOW CONSTRAINTS YIELD name RETURN count(*) AS n').data[0]['n'])\n"
    )
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"}
    run = subprocess.run(
        [sys.executable, "-I", "-c", script, str(STORE)],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout.split() == ["1", "96"]


def test_the_store_holds_what_the_export_expects() -> None:
    doc = json.loads((REPO_ROOT / "data/export/reed-v-norman.json").read_text(encoding="utf-8"))
    graph = Graph.open(STORE)
    try:
        for asof, rows in doc["expected"].items():
            held = graph.holdings("reed-premises", date.fromisoformat(asof))
            got = [[h.owner, str(h.num), str(h.den), h.paths] for h in held.owners]
            assert got == [[r["owner"], r["num"], r["den"], r["paths"]] for r in rows], asof
    finally:
        graph.close()


def test_a_rebuilt_folder_store_has_the_committed_counts(tmp_path: Path) -> None:
    store.build_folder(REED, load_rules(), tmp_path / "store")
    assert store.counts(tmp_path / "store") == store.counts(STORE)
    assert store.counts(STORE)["nodes"] > 0 and store.counts(STORE)["relationships"] > 0


def test_a_rebuilt_rl_differs_in_bytes_but_not_in_what_it_holds(tmp_path: Path) -> None:
    """Relate 1.5.0 names node segments at random, so two builds of the same store differ in
    bytes. A rebuild check compares the export and the counts, never the .rl hash."""
    assert shutil.which("relate"), "install the relate CLI 1.5.0: store.build runs relate clone"
    a, b = tmp_path / "a.rl", tmp_path / "b.rl"
    store.build(REED, load_rules(), a)
    store.build(REED, load_rules(), b)
    assert sha256(a) != sha256(b)
    assert store.counts(a) == store.counts(b) == store.counts(STORE)


def test_the_manifest_pins_every_committed_data_file() -> None:
    lines = MANIFEST.read_text(encoding="utf-8").splitlines()
    listed: dict[str, str] = {}
    for line in lines:
        digest, path = line.split("  ", 1)
        listed[path] = digest
    want = {"data/every-heir.rl", "rules/georgia.json"}
    want |= {
        p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / "data/export").glob("*.json")
    }
    assert set(listed) == want and len(want) >= 12
    for path, digest in listed.items():
        assert sha256(REPO_ROOT / path) == digest, path
    assert MANIFEST.read_text(encoding="utf-8") == store.render_manifest(REPO_ROOT)


def test_the_build_check_passes_on_the_committed_data() -> None:
    run = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "build_store.py"), "--check"],
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "store counts match" in run.stdout and "manifest is current" in run.stdout
