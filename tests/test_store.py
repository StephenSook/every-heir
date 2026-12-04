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
from typing import Any

import pytest
import relate

from everyheir import cypher, store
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
    # The count comes from a fresh graph made from ontology/every-heir.yaml, never a literal.
    fresh = Graph.new(book=load_rules())
    try:
        made = fresh.query("SHOW CONSTRAINTS YIELD name RETURN count(*) AS n")[0]["n"]
    finally:
        fresh.close()
    assert run.stdout.split() == ["1", str(made)]
    assert made > 0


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
    want = {
        "data/every-heir.rl",
        "data/rules-only.rl",
        "data/court-families.rl",
        "rules/georgia.json",
    }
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
    assert "store is current" in run.stdout and "manifest is current" in run.stdout


def reed_export() -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(
        (REPO_ROOT / "data/export/reed-v-norman.json").read_text(encoding="utf-8")
    )
    return doc


def test_the_committed_store_is_current_by_content() -> None:
    assert store.problems(STORE, reed_export()) == []


def test_a_store_with_the_same_counts_but_other_shares_is_stale(tmp_path: Path) -> None:
    """Counts alone miss a changed share: the check also compares the holdings the store
    returns at every as-of date with the export."""
    raw = json.loads(json.dumps(REED))
    raw["holdings"][0]["share"] = [1, 2]
    stale = tmp_path / "stale.rl"
    store.build(raw, load_rules(), stale)
    assert store.counts(stale) == store.counts(STORE)
    found = store.problems(stale, reed_export())
    assert found and all("holds" in line for line in found), found
    assert store.problems(tmp_path / "missing.rl", reed_export()) == [
        f"{tmp_path / 'missing.rl'} is missing"
    ]


def test_a_build_keeps_a_current_store_and_its_hash(tmp_path: Path) -> None:
    before = sha256(STORE)
    stage = tmp_path / "stage"
    stage.mkdir()
    assert store.stage_if_stale(STORE, REED, load_rules(), reed_export(), stage) is None
    assert sha256(STORE) == before and not any(stage.iterdir())
    staged = store.stage_if_stale(
        tmp_path / "every-heir.rl", REED, load_rules(), reed_export(), stage
    )
    assert staged == stage / "every-heir.rl"
    assert store.problems(staged, reed_export(), REED, load_rules()) == []


def test_a_rebuild_with_other_content_is_found_even_with_equal_owners(tmp_path: Path) -> None:
    """The node and relationship comparison catches what the owners do not: here a person's
    name, which no holding row carries."""
    raw = json.loads(json.dumps(REED))
    raw["people"][0]["name"] = raw["people"][0]["name"] + " (renamed)"
    found = store.problems(STORE, reed_export(), raw, load_rules())
    assert found == ["data/every-heir.rl holds other nodes or relationships than a rebuild"]


def test_a_store_missing_a_constraint_is_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The nodes and relationships can match a rebuild while the schema does not: a store built
    before the ontology gained Quote's cite and reading_text holds the same data and four
    constraints fewer."""
    full = cypher.ONTOLOGY.read_text(encoding="utf-8")
    trimmed = tmp_path / "older.yaml"
    kept = [line for line in full.splitlines(keepends=True) if "reading_text:" not in line]
    kept = [line for line in kept if not line.lstrip().startswith("cite: {type: STRING, must")]
    assert len(kept) == len(full.splitlines()) - 2
    trimmed.write_text("".join(kept), encoding="utf-8")
    built = tmp_path / "every-heir.rl"
    with monkeypatch.context() as m:
        m.setattr("everyheir.engine.ONTOLOGY", trimmed)
        store.build(REED, load_rules(), built)
    assert store.content(built) == store.content(STORE)
    assert len(store.constraints(built)) == len(store.constraints(STORE)) - 4
    found = store.problems(built, reed_export(), REED, load_rules())
    assert found == [
        f"{built} holds other constraints than a rebuild",
        f"{built} holds another ontology than a rebuild",
    ]
    stage = tmp_path / "stage"
    stage.mkdir()
    staged = store.stage_if_stale(built, REED, load_rules(), reed_export(), stage)
    assert staged is not None
    assert store.problems(staged, reed_export(), REED, load_rules()) == []
    assert len(store.constraints(staged)) == len(store.constraints(built)) + 4


def test_the_store_writer_accepts_only_relate_1_5_0_exactly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The CI guard compares the version exactly, so the store writer must too: a release
    candidate or a later patch whose name starts with "Relate v1.5.0" is not 1.5.0."""

    def shown(text: str) -> None:
        monkeypatch.setattr(shutil, "which", lambda _: "/bin/relate")
        monkeypatch.setattr(
            subprocess,
            "run",
            lambda *_, **__: subprocess.CompletedProcess([], 0, f"{text}\nLicense: x\n", ""),
        )

    for other in ("Relate v1.5.0rc1", "Relate v1.5.01", "Relate v1.5.0-dev"):
        shown(other)
        with pytest.raises(store.StoreError, match=r"not 1\.5\.0"):
            store.relate_cli()
    shown("Relate v1.5.0")
    assert store.relate_cli() == "/bin/relate"
