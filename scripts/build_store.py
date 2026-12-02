"""Build the committed data from rules/, families/ and sources/: the exports, the store and
the manifest.

    uv run python scripts/build_store.py            # write data/export/<id>.json,
                                                    # data/every-heir.rl, data/MANIFEST.sha256
    uv run python scripts/build_store.py --check    # exit 1 if a committed file is stale

Everything is built in a temporary folder first and moved into place only when every part
built, so a failed build leaves the committed files as they were. Writing the store needs the
relate CLI 1.5.0 (`relate clone`); the check does not.

The check compares the exports byte for byte and what a rebuilt store holds (node and
relationship counts, labels and types). It never compares the .rl's bytes: Relate 1.5.0 names
node segments at random, so two builds of the same store differ in bytes. The manifest pins
the committed .rl as built, and the check confirms every listed hash.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from everyheir import export, store
from everyheir.families import family_paths, load_family
from everyheir.rules import REPO_ROOT, load_rules

EXPORT_DIR = REPO_ROOT / "data" / "export"
KEEP = {"schema.json"}


def build_exports(out: Path) -> list[Path]:
    book = load_rules()
    written = []
    for path in family_paths(REPO_ROOT):
        raw = load_family(path)
        target = out / f"{raw['id']}.json"
        target.write_text(export.render(raw, book), encoding="utf-8")
        written.append(target)
    return written


def bundled() -> dict[str, Any]:
    return load_family(REPO_ROOT / "families" / f"{store.BUNDLED}.json")


def check_exports(fresh: list[Path]) -> list[str]:
    problems = []
    names = {p.name for p in fresh}
    for path in fresh:
        committed = EXPORT_DIR / path.name
        if not committed.exists():
            problems.append(f"data/export/{path.name} is missing")
        elif committed.read_bytes() != path.read_bytes():
            problems.append(f"data/export/{path.name} differs from a fresh build")
    for committed in sorted(EXPORT_DIR.glob("*.json")):
        if committed.name not in names | KEEP:
            problems.append(f"data/export/{committed.name} has no family file")
    return problems


def check_store(tmp: Path) -> list[str]:
    if not store.STORE.is_file():
        return ["data/every-heir.rl is missing"]
    store.build_folder(bundled(), load_rules(), tmp / "store")
    fresh, committed = store.counts(tmp / "store"), store.counts(store.STORE)
    if fresh != committed:
        return [f"data/every-heir.rl holds {committed}, a rebuild holds {fresh}"]
    return []


def check_manifest() -> list[str]:
    if not store.MANIFEST.is_file():
        return ["data/MANIFEST.sha256 is missing"]
    if store.MANIFEST.read_text(encoding="utf-8") != store.render_manifest(REPO_ROOT):
        return ["data/MANIFEST.sha256 does not match the committed files"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        (tmp / "export").mkdir()
        fresh = build_exports(tmp / "export")
        if args.check:
            problems = check_exports(fresh)
            print("data/export is current" if not problems else "data/export is stale")
            found = check_store(tmp)
            print("store counts match" if not found else "store counts differ")
            problems += found
            found = check_manifest()
            print("manifest is current" if not found else "manifest is stale")
            problems += found
            for line in problems:
                print(f"  {line}")
            if problems:
                print("run scripts/build_store.py")
            return 1 if problems else 0
        built = tmp / "every-heir.rl"
        store.build(bundled(), load_rules(), built)
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        for committed in EXPORT_DIR.glob("*.json"):
            if committed.name not in KEEP:
                committed.unlink()
        for path in fresh:
            shutil.move(path, EXPORT_DIR / path.name)
        store.STORE.unlink(missing_ok=True)
        shutil.move(built, store.STORE)
    store.MANIFEST.write_text(store.render_manifest(REPO_ROOT), encoding="utf-8")
    print(f"wrote {len(fresh)} exports, data/every-heir.rl and data/MANIFEST.sha256")
    return 0


if __name__ == "__main__":
    sys.exit(main())
