"""Build the committed data from rules/, families/ and sources/: the exports, the two stores
and the manifest.

    uv run python scripts/build_store.py            # write data/export/<id>.json,
                                                    # data/every-heir.rl, data/rules-only.rl,
                                                    # data/court-families.rl,
                                                    # data/MANIFEST.sha256
    uv run python scripts/build_store.py --check    # exit 1 if a committed file is stale

Everything is built in a temporary folder first and moved into place only when every part
built, so a failed build leaves the committed files as they were. Writing the store needs the
relate CLI 1.5.0 (`relate clone`); the check does not.

The check compares the exports byte for byte, the owners the committed store returns at every
as-of date with the bundled family's export, and every node, relationship and constraint it
holds, and its in-band ontology, with a rebuild. It never compares the .rl's bytes: Relate
1.5.0 names node segments at random, so two builds of the same store differ in bytes. So a
build rewrites the store only when its content is not current, and the manifest, which pins
the committed .rl as built, changes only then.

data/rules-only.rl holds the ontology and every rule and quote node, and no family: the store a
client copies to start its own family. Its check compares the same things with a rebuild.
data/export/rules-only.json holds what that store holds, as JSON, so a client can build its
empty graph without opening a .rl file. The check compares it with a fresh export byte for
byte, and compares the committed rules-only.rl's content with it.

data/court-families.rl holds all nine court families in one store (src/everyheir/court_store.py).
Its check compares each family's owners at every as-of date with that family's export, and what
it holds with a rebuild. It also holds each family's court opinion and figures, under its own
ontology, ontology/court-families.yaml: the build writes that file from ontology/every-heir.yaml
(court_store.court_ontology_text), and the check finds it stale when it reads otherwise.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from everyheir import court_store, export, store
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
    if export.RULES_ONLY_ID in {p.stem for p in written}:
        raise SystemExit(f"a family file takes the name {export.RULES_ONLY_ID}")
    target = out / f"{export.RULES_ONLY_ID}.json"
    target.write_text(export.render_rules_only(book), encoding="utf-8")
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


def bundled_export(fresh: list[Path]) -> dict[str, Any]:
    path = next(p for p in fresh if p.name == f"{store.BUNDLED}.json")
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


def family_exports(fresh: list[Path]) -> list[dict[str, Any]]:
    """Every family's fresh export, in family file order."""
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in fresh
        if path.stem != export.RULES_ONLY_ID
    ]


def court_families() -> list[dict[str, Any]]:
    return [load_family(path) for path in family_paths(REPO_ROOT)]


def court_ontology_problems() -> list[str]:
    path = court_store.COURT_ONTOLOGY
    if not path.is_file() or path.read_text(encoding="utf-8") != court_store.court_ontology_text():
        return [f"{store.shown(path)} is not ontology/every-heir.yaml with the court opinion added"]
    return []


def rules_only_export(fresh: list[Path]) -> dict[str, Any]:
    path = next(p for p in fresh if p.name == f"{export.RULES_ONLY_ID}.json")
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


def check_manifest() -> list[str]:
    if not store.MANIFEST.is_file():
        return ["data/MANIFEST.sha256 is missing"]
    try:
        fresh = store.render_manifest(REPO_ROOT)
    except store.StoreError as error:
        return [str(error)]
    if store.MANIFEST.read_text(encoding="utf-8") != fresh:
        return ["data/MANIFEST.sha256 does not match the committed files"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args()
    try:
        return run(args.check)
    except store.StoreError as error:
        print(f"build_store: {error}")
        return 1


def run(check: bool) -> int:
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        (tmp / "export").mkdir()
        fresh = build_exports(tmp / "export")
        if check:
            problems = check_exports(fresh)
            print("data/export is current" if not problems else "data/export is stale")
            found = store.problems(store.STORE, bundled_export(fresh), bundled(), load_rules())
            print("store is current" if not found else "store is stale")
            problems += found
            found = store.rules_only_problems(store.RULES_ONLY, load_rules())
            found += store.rules_only_export_problems(store.RULES_ONLY, rules_only_export(fresh))
            print("rules-only store is current" if not found else "rules-only store is stale")
            problems += found
            found = court_store.problems(
                court_store.COURT_STORE, family_exports(fresh), court_families(), load_rules()
            )
            print(
                "court families store is current" if not found else "court families store is stale"
            )
            problems += found
            found = court_ontology_problems()
            print("court ontology is current" if not found else "court ontology is stale")
            problems += found
            found = check_manifest()
            print("manifest is current" if not found else "manifest is stale")
            problems += found
            for line in problems:
                print(f"  {line}")
            if problems:
                print("run scripts/build_store.py")
            return 1 if problems else 0
        staged = store.stage_if_stale(
            store.STORE, bundled(), load_rules(), bundled_export(fresh), tmp
        )
        (tmp / "rules").mkdir()
        staged_rules = store.stage_rules_only_if_stale(
            store.RULES_ONLY, load_rules(), tmp / "rules"
        )
        if court_ontology_problems():
            court_store.COURT_ONTOLOGY.write_text(
                court_store.court_ontology_text(), encoding="utf-8"
            )
        (tmp / "court").mkdir()
        staged_court = court_store.stage_if_stale(
            court_store.COURT_STORE,
            court_families(),
            load_rules(),
            family_exports(fresh),
            tmp / "court",
        )
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        for committed in EXPORT_DIR.glob("*.json"):
            if committed.name not in KEEP:
                committed.unlink()
        for path in fresh:
            shutil.move(path, EXPORT_DIR / path.name)
        if staged is not None:
            store.STORE.unlink(missing_ok=True)
            shutil.move(staged, store.STORE)
        if staged_rules is not None:
            store.RULES_ONLY.unlink(missing_ok=True)
            shutil.move(staged_rules, store.RULES_ONLY)
        if staged_court is not None:
            court_store.COURT_STORE.unlink(missing_ok=True)
            shutil.move(staged_court, court_store.COURT_STORE)
    store.MANIFEST.write_text(store.render_manifest(REPO_ROOT), encoding="utf-8")
    kept = "rewrote" if staged is not None else "kept the current"
    kept_rules = "rewrote" if staged_rules is not None else "kept the current"
    kept_court = "rewrote" if staged_court is not None else "kept the current"
    print(
        f"wrote {len(fresh)} exports and data/MANIFEST.sha256, {kept} data/every-heir.rl,"
        f" {kept_rules} data/rules-only.rl, {kept_court} data/court-families.rl"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
