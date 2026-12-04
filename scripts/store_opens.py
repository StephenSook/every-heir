"""Open a committed store the way a reader would, and check what it holds.

    uv run python scripts/store_opens.py data/every-heir.rl
    uv run python scripts/store_opens.py OTHER.rl --sha256 HEX

RELATE_PREVIEW is removed before Relate is imported, so the store has to carry its ontology
itself. The script runs these checks in order.
- The file exists.
- Its SHA-256 matches data/MANIFEST.sha256 for data/every-heir.rl or the value from --sha256.
- It opens read-only and reports the version from --relate-version. The default is 1.5.0.
- The owners on every as-of date match data/export/reed-v-norman.json.
- Its SHA-256 is the same after it was opened.
Then it prints the owners on the last date, with the names the store holds. Any failure
exits 1 with the reason. Not legal advice.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

PIN = "1.5.0"
REPO = Path(__file__).resolve().parent.parent
MANIFEST = REPO / "data" / "MANIFEST.sha256"
EXPORT = REPO / "data" / "export" / "reed-v-norman.json"
LISTED = "data/every-heir.rl"


class Failed(Exception):
    """A check did not pass; the message says which."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_sha256() -> str:
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if name == LISTED:
            return digest
    raise Failed(f"{MANIFEST.relative_to(REPO)} lists no {LISTED}")


def check(path: Path, expected: str | None, relate_version: str = PIN) -> list[str]:
    os.environ.pop("RELATE_PREVIEW", None)
    import relate

    from everyheir import store
    from everyheir.cypher import query
    from everyheir.engine import Graph

    if not path.is_file():
        if path.resolve() == store.STORE.resolve():
            raise Failed(store.missing(store.STORE))
        raise Failed(
            f"{path} does not exist: give the path of a .rl store, such as data/every-heir.rl"
        )
    source = "--sha256" if expected else MANIFEST.relative_to(REPO).as_posix()
    want = expected or manifest_sha256()
    before = sha256(path)
    if before != want:
        raise Failed(f"sha256 {before} does not match the expected sha256 {want} ({source})")
    doc: dict[str, Any] = json.loads(EXPORT.read_text(encoding="utf-8"))
    export = EXPORT.relative_to(REPO).as_posix()
    try:
        graph = Graph.open(path)
        try:
            version = graph.query(query("engine_version"))[0]["version"]
        finally:
            graph.close()
        found = store.holdings(path, doc)
    except relate.RelateNativeError as error:
        raise Failed(f"{path.name} did not open read-only: {error}") from error
    if version != relate_version:
        raise Failed(f"{path.name} reports Relate {version}, not {relate_version}")
    for asof, rows in found.items():
        if rows != doc["expected"][asof]:
            raise Failed(f"{path.name} holds other owners on {asof} than {export}")
    if sha256(path) != before:
        raise Failed(f"{path.name} changed when it was opened read-only")
    last = max(doc["expected"])
    graph = Graph.open(path)
    try:
        lines = [
            f"sha256 {before}",
            f"matches {source}",
            f"Relate {version}, opened read-only with no RELATE_PREVIEW",
            f"owners equal {export} on {len(found)} dates",
            "sha256 unchanged after opening",
            "",
        ]
        for tract in doc["facts"]["tracts"]:
            held = graph.holdings(tract["id"], date.fromisoformat(last))
            lines.append(f"{tract['name']} ({tract['id']}), as of {last}")
            lines += [f"  {h.owner:<22} {f'{h.num}/{h.den}':<6} {h.name}" for h in held.owners]
    finally:
        graph.close()
    return [*lines, "", "Not legal advice."]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python scripts/store_opens.py")
    parser.add_argument("store", type=Path, help="the .rl file to open")
    parser.add_argument("--sha256", help="the expected SHA-256 instead of the manifest's")
    parser.add_argument("--relate-version", default=PIN, help="the expected Relate version")
    args = parser.parse_args(argv)
    try:
        lines = check(args.store, args.sha256, args.relate_version)
    except Failed as failure:
        print(f"{args.store.name}: {failure}")
        return 1
    print(f"{args.store}")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
