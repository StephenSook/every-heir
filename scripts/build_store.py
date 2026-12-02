"""Build the committed data from rules/, families/ and sources/: one export per family.

    uv run python scripts/build_store.py            # write data/export/<id>.json
    uv run python scripts/build_store.py --check    # exit 1 if a committed file differs

Everything is built in a temporary folder first and moved into place only when every family
built, so a failed build leaves the committed files as they were.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from everyheir import export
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


def check(fresh: list[Path]) -> list[str]:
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        fresh = build_exports(Path(tmp))
        if args.check:
            problems = check(fresh)
            for line in problems:
                print(line)
            print("data/export is current" if not problems else "run scripts/build_store.py")
            return 1 if problems else 0
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        for committed in EXPORT_DIR.glob("*.json"):
            if committed.name not in KEEP:
                committed.unlink()
        for path in fresh:
            shutil.move(path, EXPORT_DIR / path.name)
    print(f"wrote {len(fresh)} exports to data/export")
    return 0


if __name__ == "__main__":
    sys.exit(main())
