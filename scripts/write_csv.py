#!/usr/bin/env python3
"""Write each court family's settled graph as CSV files that `relate import` reads.

    python3 scripts/write_csv.py           # write data/csv/<family>/*.csv from data/export
    python3 scripts/write_csv.py --check   # fail if the committed files differ

One folder per family export. Node files are people.csv (Person) and tracts.csv (Tract).
Relationship files are held.csv (HELD), passed_to.csv (PASSED_TO, one row per share of a settled
death), child_of.csv (CHILD_OF), married.csv (MARRIED) and died_with.csv (DIED_WITH). A file is
written only when it has rows, since `relate import` refuses a file with only a header. Headers
use neo4j-admin types, so dates import as dates and each share's numerator and denominator as
whole numbers, the same values the engine wrote. The rules, the store and the exports stay as
they are.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "data" / "export"
OUT = ROOT / "data" / "csv"
PERSON_DATES = ("born_from", "born_to", "died_from", "died_to", "alive_on")

# file name -> (--nodes or --relationships, label or type), in the order they're imported.
FILES = {
    "people.csv": ("--nodes", "Person"),
    "tracts.csv": ("--nodes", "Tract"),
    "held.csv": ("--relationships", "HELD"),
    "passed_to.csv": ("--relationships", "PASSED_TO"),
    "child_of.csv": ("--relationships", "CHILD_OF"),
    "married.csv": ("--relationships", "MARRIED"),
    "died_with.csv": ("--relationships", "DIED_WITH"),
}


def table(header: list[str], rows: list[list[Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows([["" if v is None else v for v in row] for row in rows])
    return out.getvalue()


def family_files(export: dict[str, Any]) -> dict[str, str]:
    """The CSV files for one family export, by file name. Files with no rows are left out."""
    facts = export["facts"]
    people = {p["id"]: p for p in facts["people"]}
    person_header = ["id:ID", "name:string", "sex:string"]
    person_header += [f"{key}:date" for key in PERSON_DATES] + ["spouse_election:string"]
    passed = []
    for death in export["deaths"]:
        if not death["settled"]:
            continue
        died = people[death["person"]]
        for share in death["shares"]:
            passed.append(
                [
                    death["person"],
                    share["heir"],
                    int(share["num"]),
                    int(share["den"]),
                    died["died_from"],
                    died["died_to"],
                    death["era"],
                    share["quote_id"],
                ]
            )
    tables = {
        "people.csv": (
            person_header,
            [
                [p["id"], p["name"], p["sex"], *(p[k] for k in PERSON_DATES), p["spouse_election"]]
                for p in sorted(facts["people"], key=lambda p: p["id"])
            ],
        ),
        "tracts.csv": (
            ["id:ID", "name:string"],
            [[t["id"], t["name"]] for t in sorted(facts["tracts"], key=lambda t: t["id"])],
        ),
        "held.csv": (
            [":START_ID", ":END_ID", "num:int", "den:int"],
            sorted([h["person"], h["tract"], int(h["num"]), int(h["den"])] for h in facts["held"]),
        ),
        "passed_to.csv": (
            [
                ":START_ID",
                ":END_ID",
                "num:int",
                "den:int",
                "died_from:date",
                "died_to:date",
                "rule:string",
                "quote:string",
            ],
            sorted(passed, key=lambda row: (row[0], row[1])),
        ),
        "child_of.csv": (
            [":START_ID", ":END_ID"],
            sorted([c["child"], c["parent"]] for c in facts["child_of"]),
        ),
        "married.csv": (
            [":START_ID", ":END_ID"],
            sorted([m["a"], m["b"]] for m in facts["married"]),
        ),
        "died_with.csv": (
            [":START_ID", ":END_ID"],
            sorted([d["a"], d["b"]] for d in facts["died_with"]),
        ),
    }
    return {name: table(header, rows) for name, (header, rows) in tables.items() if rows}


def render(exports: Path = EXPORTS) -> dict[str, dict[str, str]]:
    """Every family's files, by folder name. Exports with no people (rules-only, schema) are
    skipped."""
    out = {}
    for path in sorted(exports.glob("*.json")):
        export = json.loads(path.read_text(encoding="utf-8"))
        if export.get("facts", {}).get("people"):
            out[path.stem] = family_files(export)
    return out


def import_argv(folder: Path, store: Path) -> list[str]:
    """The `relate import` command that builds a new store at `store` from one family's folder."""
    argv = ["relate", "import", "--database", str(store)]
    for name, (flag, tag) in FILES.items():
        if (folder / name).is_file():
            argv += [flag, f"{tag}={folder / name}"]
    return argv


def on_disk(out: Path) -> dict[str, dict[str, str]]:
    if not out.is_dir():
        return {}
    return {
        folder.name: {f.name: f.read_text(encoding="utf-8") for f in sorted(folder.iterdir())}
        for folder in sorted(out.iterdir())
        if folder.is_dir()
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="write_csv.py")
    parser.add_argument("--check", action="store_true", help="fail if the files differ")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    fresh = render()
    if args.check:
        stray = (
            sorted(p.name for p in args.out.iterdir() if not p.is_dir())
            if args.out.is_dir()
            else []
        )
        if on_disk(args.out) != fresh or stray:
            print(f"{args.out} is stale: run python3 scripts/write_csv.py", file=sys.stderr)
            return 1
        print(f"{len(fresh)} families' CSV files match the exports")
        return 0
    for family, files in fresh.items():
        folder = args.out / family
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8")
    print(f"wrote CSV files for {len(fresh)} families to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
