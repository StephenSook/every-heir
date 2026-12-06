"""Settle a pinned set of generated families through the graph and check each against a plain
recursive split of its tree, worked out in Python without the graph (everyheir.split_check).

    uv run python scripts/split_check.py            # run the families and print the result line
    uv run python scripts/split_check.py --write    # also record it in results/split-check.json
    uv run python scripts/split_check.py --check    # run them and compare with the record

The record pins the seed, the count, the result, the Relate version, and the SHA-256 of the
engine, the rules, the sources they quote and the walk's own module, so FACTS
(scripts/make_facts.py) refuses a record any of them has outgrown. Its settled, shares and
refused counts are recounted from the seed.
tests/test_split_check.py settles the first 30 of the same families on every test run.
"""

from __future__ import annotations

import argparse
import json
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any

from everyheir import court_check as cc
from everyheir import split_check
from everyheir.rules import REPO_ROOT

RECORD = split_check.RECORD
NOTE = (
    "Written by scripts/split_check.py --write: the families everyheir.split_check generates from"
    " this seed, each settled through the graph and compared with a plain recursive split of its"
    " tree, worked out in Python without the graph. The shares settle returns and the owners"
    " holdings.cypher reads back from the graph must both equal the walk's."
)


def record(matched: int, total: int, root: Path = REPO_ROOT) -> dict[str, Any]:
    return {
        "note": NOTE,
        "seed": split_check.SEED,
        "families": total,
        "matched": matched,
        # What the walk alone says of them: how many settle, with how many heir shares, and how
        # many it refuses. A match is the same shares, or the same refusal.
        **split_check.outcomes(),
        "line": split_check.line(matched, total),
        "engine_sha256": cc.engine_sha256(root),
        "rules_sha256": split_check.rules_sha256(root),
        "sources_sha256": split_check.sources_sha256(root),
        "split_check_sha256": split_check.module_sha256(root),
        "relate_version": version("relate-db"),
    }


def render(doc: dict[str, Any]) -> str:
    return json.dumps(doc, indent=2) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help=f"record the result in {RECORD}")
    mode.add_argument("--check", action="store_true", help=f"compare the result with {RECORD}")
    args = parser.parse_args(argv)
    matched, total = split_check.run()
    print(split_check.line(matched, total))
    path = REPO_ROOT / RECORD
    if args.write:
        path.write_text(render(record(matched, total)), encoding="utf-8")
        print(f"wrote {RECORD.as_posix()}")
    elif args.check:
        if not path.is_file():
            print(f"{RECORD.as_posix()} is missing: run with --write", file=sys.stderr)
            return 1
        if path.read_text(encoding="utf-8") != render(record(matched, total)):
            print(f"{RECORD.as_posix()} is stale: run with --write", file=sys.stderr)
            return 1
        print(f"{RECORD.as_posix()} is current")
    return 0 if matched == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
