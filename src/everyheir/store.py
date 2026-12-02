"""The committed store, data/every-heir.rl, and data/MANIFEST.sha256 that pins it.

The store holds the bundled family (Reed v. Norman), settled in release mode, with its rule
eras, quotes and the ontology. It is built as a folder store by Graph.new, which applies the
ontology and writes the preview opt-in in-band, and then copied into one .rl file with
`relate clone`. The copy keeps the ontology and the opt-in, so every later open (Python, the
CLI, MCP, the phones) enforces the same schema with no environment variable.

A Relate 1.5.0 .rl is not byte-reproducible: node segment names are random, so two builds of
the same store differ in bytes. MANIFEST.sha256 pins the committed file as built. A rebuild
check compares what the store holds (node and relationship counts, labels, types) and the
exports, never the .rl hash.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import relate

from everyheir import export
from everyheir.families import build_graph
from everyheir.rules import REPO_ROOT, RuleBook

STORE = REPO_ROOT / "data" / "every-heir.rl"
MANIFEST = REPO_ROOT / "data" / "MANIFEST.sha256"
BUNDLED = "reed-v-norman"
RELATE_CLI_VERSION = "Relate v1.5.0"


class StoreError(RuntimeError):
    """The store could not be built."""


def build_folder(raw: dict[str, Any], book: RuleBook, path: Path) -> list[dict[str, Any]]:
    """Build the family into a new folder store and settle its deaths as the export does."""
    graph = build_graph(raw, book, path=path)
    try:
        deaths = export.replay(graph, raw)
        graph.flush()
    finally:
        graph.close()
    return deaths


def relate_cli() -> str:
    path = shutil.which("relate")
    if path is None:
        raise StoreError("the relate CLI 1.5.0 is needed to write the .rl (relate clone)")
    shown = subprocess.run([path, "--version"], capture_output=True, text=True, check=True)
    if not shown.stdout.startswith(RELATE_CLI_VERSION):
        raise StoreError(f"the relate CLI is {shown.stdout.strip()!r}, not 1.5.0")
    return path


def build(raw: dict[str, Any], book: RuleBook, dest: Path) -> list[dict[str, Any]]:
    """Write the family's settled store to dest, one .rl file."""
    if dest.suffix != ".rl" or dest.exists():
        raise StoreError(f"{dest} must be a new path ending in .rl")
    cli = relate_cli()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "store"
        deaths = build_folder(raw, book, folder)
        run = subprocess.run(
            [cli, "clone", str(folder), str(dest)],
            capture_output=True,
            text=True,
            env={**os.environ, "DO_NOT_TRACK": "1"},
            timeout=120,
        )
        if run.returncode != 0:
            raise StoreError(f"relate clone failed: {run.stderr.strip()}")
    return deaths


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


def manifest_paths(root: Path = REPO_ROOT) -> list[Path]:
    exports = sorted((root / "data" / "export").glob("*.json"))
    return [root / "data" / "every-heir.rl", *exports, root / "rules" / "georgia.json"]


def render_manifest(root: Path = REPO_ROOT) -> str:
    lines = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root).as_posix()}"
        for p in manifest_paths(root)
    ]
    return "\n".join(lines) + "\n"
