"""The committed stores, data/every-heir.rl and data/rules-only.rl, and data/MANIFEST.sha256
that pins them. data/rules-only.rl holds the ontology and every rule and quote node and no
family: a client copies it, opens the copy for writing, and enters its own family.

The store holds the bundled family (Reed v. Norman), settled in release mode, with its rule
eras, quotes and the ontology. It is built as a folder store by Graph.new, which applies the
ontology and writes the preview opt-in in-band, and then copied into one .rl file with
`relate clone`. The copy keeps the ontology and the opt-in, so every later open (Python, the
CLI, MCP, the phones) enforces the same schema with no environment variable.

A Relate 1.5.0 .rl is not byte-reproducible: node segment names are random, so two builds of
the same store differ in bytes. MANIFEST.sha256 pins the committed file as built. A rebuild
check compares what the store holds (its nodes, relationships, constraints and in-band
ontology) and the exports, never the .rl hash.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

import relate

from everyheir import export
from everyheir.cypher import query
from everyheir.engine import Graph
from everyheir.families import build_graph
from everyheir.rules import REPO_ROOT, RuleBook

STORE = REPO_ROOT / "data" / "every-heir.rl"
RULES_ONLY = REPO_ROOT / "data" / "rules-only.rl"
MANIFEST = REPO_ROOT / "data" / "MANIFEST.sha256"
BUNDLED = "reed-v-norman"
RELATE_CLI_VERSION = "Relate v1.5.0"


class StoreError(RuntimeError):
    """The store could not be built."""


def shown(path: Path, root: Path = REPO_ROOT) -> str:
    """A path as a message names it: relative to the repo when it's inside, else in full."""
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)


def missing(path: Path, root: Path = REPO_ROOT) -> str:
    """The message for a file that isn't there. A committed file (one the manifest pins) gets the
    step that brings it back. Any other path is named alone."""
    if not path.is_relative_to(root):
        return f"{path} is missing"
    name = path.relative_to(root).as_posix()
    committed = {p.relative_to(root).as_posix() for p in manifest_paths(root)}
    if name not in committed:
        return f"{name} is missing"
    return f"{name} is missing: restore it with `git checkout -- {name}`"


def pinned(path: Path, root: Path = REPO_ROOT) -> str | None:
    """The SHA-256 the root's data/MANIFEST.sha256 pins for path, or None when it pins none."""
    manifest = root / "data" / "MANIFEST.sha256"
    if not manifest.is_file() or not path.is_relative_to(root):
        return None
    name = path.relative_to(root).as_posix()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, _, listed = line.partition("  ")
        if listed == name:
            return digest
    return None


def unpinned(path: Path, root: Path = REPO_ROOT) -> str | None:
    """Why a committed file's bytes can't be trusted, or None when they match the manifest's
    pin. The CLI checks this before it opens the committed store, as the page and the phones
    check theirs."""
    name = shown(path, root)
    want = pinned(path, root)
    if want is None:
        return f"data/MANIFEST.sha256 pins no SHA-256 for {name}"
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != want:
        return (
            f"{name} has SHA-256 {got}, but data/MANIFEST.sha256 pins {want}: restore it with"
            f" `git checkout -- {name}`"
        )
    return None


def build_folder(raw: dict[str, Any], book: RuleBook, path: Path) -> list[dict[str, Any]]:
    """Build the family into a new folder store and settle its deaths as the export does."""
    graph = build_graph(raw, book, path=path)
    try:
        deaths = export.replay(graph, raw)
        graph.flush()
    finally:
        graph.close()
    return deaths


def relate_cli(purpose: str = "write the .rl (relate clone)") -> str:
    """The relate CLI 1.5.0 on PATH. purpose says what it's needed for, in the refusal."""
    path = shutil.which("relate")
    if path is None:
        raise StoreError(
            f"the relate CLI 1.5.0 is needed to {purpose}: run bash scripts/install-relate.sh"
        )
    shown = subprocess.run([path, "--version"], capture_output=True, text=True, check=True)
    # The first line names the version. Compare it whole, as the CI guard does, so "v1.5.0rc1"
    # or "v1.5.01" doesn't pass as 1.5.0.
    first = (shown.stdout.splitlines() or [""])[0].strip()
    if first != RELATE_CLI_VERSION:
        raise StoreError(f"the relate CLI is {first!r}, not 1.5.0")
    return path


def build_rules_folder(book: RuleBook, path: Path) -> None:
    """A new folder store holding the ontology and every rule and quote node, and no family."""
    graph = Graph.new(book=book, path=path)
    try:
        graph.flush()
    finally:
        graph.close()


def _clone(folder: Path, dest: Path, cli: str) -> None:
    run = subprocess.run(
        [cli, "clone", str(folder), str(dest)],
        capture_output=True,
        text=True,
        env={**os.environ, "DO_NOT_TRACK": "1"},
        timeout=120,
    )
    if run.returncode != 0:
        raise StoreError(f"relate clone failed: {run.stderr.strip()}")


def _new_rl(dest: Path) -> str:
    if dest.suffix != ".rl" or dest.exists():
        raise StoreError(f"{dest} must be a new path ending in .rl")
    return relate_cli()


def build(raw: dict[str, Any], book: RuleBook, dest: Path) -> list[dict[str, Any]]:
    """Write the family's settled store to dest, one .rl file."""
    cli = _new_rl(dest)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "store"
        deaths = build_folder(raw, book, folder)
        _clone(folder, dest, cli)
    return deaths


def build_rules_only(book: RuleBook, dest: Path) -> None:
    """Write the rules-only store to dest, one .rl file: the start of a client's own family."""
    cli = _new_rl(dest)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "store"
        build_rules_folder(book, folder)
        _clone(folder, dest, cli)


def counts(path: Path) -> dict[str, Any]:
    """What a store holds, read without Cypher: comparable across rebuilds."""
    db = relate.Database(str(path), read_only=True)
    try:
        return {
            "nodes": db.node_count(),
            "relationships": db.relationship_count(),
            "labels": sorted(db.labels()),
            "types": sorted(db.relationship_types()),
        }
    finally:
        db.close()


def _plain(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in sorted(value.items())}
    return value


def content(path: Path) -> list[str]:
    """Every node and relationship a store holds, as sorted JSON lines: equal for two builds
    of the same family even though their .rl bytes differ."""
    db = relate.Database(str(path), read_only=True)
    try:
        rows = [{"node": _plain(r)} for r in db.execute(query("store_nodes")).data]
        rels = db.execute(query("store_relationships")).data
        rows += [{"relationship": _plain(r)} for r in rels]
    finally:
        db.close()
    return sorted(json.dumps(r, sort_keys=True, ensure_ascii=False) for r in rows)


def constraints(path: Path) -> list[str]:
    """Every constraint a store holds, name and definition, as sorted JSON lines (the row's
    internal id left out)."""
    db = relate.Database(str(path), read_only=True)
    try:
        rows = db.execute(query("store_constraints")).data
    finally:
        db.close()
    return sorted(
        json.dumps({k: v for k, v in r.items() if k != "id"}, sort_keys=True) for r in rows
    )


def indexes(path: Path) -> list[str]:
    """Every full-text index a store holds, with its analyzer, as sorted JSON lines."""
    db = relate.Database(str(path), read_only=True)
    try:
        rows = db.execute(query("store_indexes")).data
    finally:
        db.close()
    return sorted(json.dumps(r, sort_keys=True) for r in rows)


def ontology(path: Path) -> str:
    """The ontology a store carries in-band, as db.ontology.get() returns it."""
    db = relate.Database(str(path), read_only=True)
    try:
        text: str = db.execute(query("store_ontology")).data[0]["ontology"]
    finally:
        db.close()
    return text


def holdings(path: Path, doc: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """The owners a store returns at each of the export's as-of dates, in the export's rows."""
    graph = Graph.open(path)
    try:
        out: dict[str, list[dict[str, Any]]] = {}
        for asof in doc["expected"]:
            rows: list[dict[str, Any]] = []
            for tract in doc["facts"]["tracts"]:
                held = graph.holdings(tract["id"], date.fromisoformat(asof))
                rows += [
                    {
                        "tract": tract["id"],
                        "owner": h.owner,
                        "num": str(h.num),
                        "den": str(h.den),
                        "paths": h.paths,
                        "died_unsettled": h.died_unsettled,
                    }
                    for h in held.owners
                ]
            out[asof] = rows
        return out
    finally:
        graph.close()


def problems(
    path: Path,
    doc: dict[str, Any],
    raw: dict[str, Any] | None = None,
    book: RuleBook | None = None,
) -> list[str]:
    """Why a store is not current: its owners at an as-of date differ from the export's, or,
    given the family and the rules, it holds other nodes, relationships, constraints or
    ontology than a rebuild from ontology/every-heir.yaml."""
    if not path.is_file():
        return [missing(path)]
    found = [
        f"{shown(path)} holds other owners on {asof} than the export"
        for asof, rows in holdings(path, doc).items()
        if rows != doc["expected"][asof]
    ]
    if raw is not None and book is not None:
        with tempfile.TemporaryDirectory() as tmp:
            build_folder(raw, book, Path(tmp) / "store")
            found += _differences(Path(tmp) / "store", path, shown(path))
    return found


def _differences(fresh: Path, path: Path, name: str) -> list[str]:
    """How a store differs from a fresh build of it, in what it holds."""
    found = []
    if content(fresh) != content(path):
        found.append(f"{name} holds other nodes or relationships than a rebuild")
    if constraints(fresh) != constraints(path):
        found.append(f"{name} holds other constraints than a rebuild")
    if indexes(fresh) != indexes(path):
        found.append(f"{name} holds other full-text indexes than a rebuild")
    if ontology(fresh) != ontology(path):
        found.append(f"{name} holds another ontology than a rebuild")
    return found


def rules_only_problems(path: Path, book: RuleBook) -> list[str]:
    """Why the rules-only store is not current: it holds other nodes, relationships,
    constraints or ontology than a rebuild from the rules and ontology/every-heir.yaml."""
    if not path.is_file():
        return [missing(path)]
    with tempfile.TemporaryDirectory() as tmp:
        build_rules_folder(book, Path(tmp) / "store")
        return _differences(Path(tmp) / "store", path, shown(path))


def rules_only_export_problems(path: Path, doc: dict[str, Any]) -> list[str]:
    """Why data/rules-only.rl and data/export/rules-only.json disagree: the store holds other
    content than the export says."""
    if not path.is_file():
        return [missing(path)]
    graph = Graph.open(path)
    try:
        held = export.graph_content(graph)
    finally:
        graph.close()
    if held != doc["store"]:
        return [f"{shown(path)} holds other content than data/export/rules-only.json"]
    return []


def stage_rules_only_if_stale(path: Path, book: RuleBook, stage: Path) -> Path | None:
    """Build a new rules-only store into `stage` only when the one at `path` is not current."""
    if not rules_only_problems(path, book):
        return None
    built = stage / path.name
    build_rules_only(book, built)
    return built


def stage_if_stale(
    path: Path, raw: dict[str, Any], book: RuleBook, doc: dict[str, Any], stage: Path
) -> Path | None:
    """Build a new store into `stage` only when the one at `path` is not current, so a build
    that changes nothing in it keeps its bytes and its pinned hash. Returns the staged file to
    move into place, or None."""
    if not problems(path, doc, raw, book):
        return None
    built = stage / path.name
    build(raw, book, built)
    return built


def manifest_paths(root: Path = REPO_ROOT) -> list[Path]:
    exports = sorted((root / "data" / "export").glob("*.json"))
    stores = [
        root / "data" / "every-heir.rl",
        root / "data" / "rules-only.rl",
        root / "data" / "court-families.rl",
    ]
    return [*stores, *exports, root / "rules" / "georgia.json"]


def render_manifest(root: Path = REPO_ROOT) -> str:
    for path in manifest_paths(root):
        if not path.is_file():
            raise StoreError(missing(path, root))
    lines = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root).as_posix()}"
        for p in manifest_paths(root)
    ]
    return "\n".join(lines) + "\n"
