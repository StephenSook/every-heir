"""Count the Relate capability families the judged path uses, by grep (plan 7.2, 11.6).

The judged path is the code a judge runs or reads as the product: src/, cypher/, ontology/,
web/src/, scripts/judge-demo.sh and the command lines in the README and docs/try-it.md. Tests
are never counted. Each family is found by the call or statement that uses it, and every hit is
printed with its file and line, so a person can check that the use is real.

    uv run python scripts/relate_footprint.py              # print the count and the hits
    uv run python scripts/relate_footprint.py --min 11     # exit 1 below 11 families

A walk that reads no files fails, so "0 families" can never pass for a clean result.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

JUDGED = ("src/", "cypher/", "ontology/", "web/src/", "scripts/judge-demo.sh", "README.md")
TESTS = re.compile(r"(^|/)(tests?|e2e)/|(^|/)test_[^/]*\.py$|\.(test|spec)\.[a-z]+$")
# Count only commands from the README and the examples it links.
COMMAND_DOCS = ("README.md", "docs/try-it.md")
README_FAMILIES = frozenset({2, 15, 16, 17, 18})


@dataclass(frozen=True)
class Family:
    number: int
    name: str
    pattern: re.Pattern[str]


def _f(number: int, name: str, pattern: str) -> Family:
    return Family(number, name, re.compile(pattern))


# The 24 families a judge can notice (TECH-AND-SPONSORS 2.6), each with the use that shows it.
FAMILIES = (
    _f(1, "embedded open", r"relate\.Database\("),
    _f(2, "CLI with JSON output", r"--mode jsonl"),
    _f(3, "committed single-file store", r"data/[\w-]+\.rl\b"),
    _f(4, "constraints and indexes", r"CREATE CONSTRAINT|SHOW CONSTRAINTS"),
    _f(5, "graph types (the ontology, applied)", r"GRAPH TYPE|db\.ontology\.apply\(\)"),
    _f(6, "multi-hop and quantified paths", r"[->]\{\d+,\d*\}\("),
    _f(7, "path selectors and shortest paths", r"\b(ANY|ALL) SHORTEST\b"),
    _f(8, "vector search", r"VECTOR INDEX|db\.index\.vector|vector\.similarity"),
    _f(9, "full-text search", r"FULLTEXT"),
    _f(10, "hybrid retrieval", r"\bhybrid_search\b|HYBRID SEARCH"),
    _f(11, "geospatial", r"\bpoint\(\{|point\.distance"),
    _f(12, "temporal modelling", r"\bdate\(\$\w+\)"),
    _f(13, "transactions", r"\bbegin_transaction\("),
    _f(14, "EXPLAIN and PROFILE shown to a user", r"[\"'`](EXPLAIN|PROFILE) "),
    _f(15, "MCP driven by an agent host", r"relate serve --mcp\b"),
    _f(16, "agent skill", r"relate skill install\b"),
    _f(17, "Bolt or HTTP", r"relate serve --http\b|bolt://"),
    _f(18, "pull and push", r"relate (pull|push)\b"),
    _f(19, "WASM in a page", r"@relate/relate-wasm"),
    _f(20, "extensions", r"relate extension\b|(INSTALL|LOAD) EXTENSION"),
    _f(21, "markdown vault", r"relate vault\b"),
    _f(22, "Arrow or pandas handoff", r"\bto_arrow\(|\bto_pandas\(|import pyarrow"),
    _f(23, "read-only follower", r"--follower\b|\bfollower=True"),
    _f(24, "safe mode used on purpose", r"--safe-mode\b|\bsafe_mode="),
)


def judged_files(root: Path) -> list[str]:
    """Tracked files on the judged path, tests left out."""
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--", *JUDGED],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split("\n")
    names = set(listed)
    names.update(name for name in COMMAND_DOCS if (root / name).is_file())
    return sorted(name for name in names if name and not TESTS.search(name))


def footprint(root: Path) -> tuple[dict[int, list[str]], int]:
    """Each family the judged path uses, with its hits as file:line, and the files read."""
    names = judged_files(root)
    tracked = set(
        subprocess.run(
            ["git", "-C", str(root), "ls-files"], check=True, capture_output=True, text=True
        ).stdout.split("\n")
    )
    found: dict[int, list[str]] = {}
    for name in names:
        try:
            lines = (root / name).read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        for number, line in enumerate(lines, start=1):
            for family in FAMILIES:
                match = family.pattern.search(line)
                if not match or (name in COMMAND_DOCS and family.number not in README_FAMILIES):
                    continue
                # A store counts only if the file it names is committed.
                if family.number != 3 or match.group(0) in tracked:
                    found.setdefault(family.number, []).append(f"{name}:{number}")
    return dict(sorted(found.items())), len(names)


def in_code(found: dict[int, list[str]]) -> set[int]:
    """The families with a hit outside the README: code a judge runs, not a command line they
    read. The rest are only in the command lines of the README and docs/try-it.md."""
    return {
        number
        for number, hits in found.items()
        if any(hit.split(":", 1)[0] not in COMMAND_DOCS for hit in hits)
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--min", type=int, default=0, help="fail below this many families")
    parser.add_argument("--list", action="store_true", help="show every match with its line number")
    args = parser.parse_args(argv)
    found, walked = footprint(Path(args.root))
    if walked == 0:
        print("FAIL walked 0 files on the judged path: nothing was counted")
        return 1
    for family in FAMILIES:
        hits = found.get(family.number)
        where = "-"
        if hits:
            where = "\n    ".join(hits) if args.list else f"{hits[0]} (+{len(hits) - 1} more)"
        print(f"{family.number:2} {'yes' if hits else 'no ':3} {family.name}: {where}")
    code = in_code(found)
    print(
        f"{len(found)} of 24 capability families on the judged path (walked {walked} files):"
        f" {len(code)} in code, {len(found) - len(code)} only in command lines"
        " in the README or docs/try-it.md"
    )
    if len(found) < args.min:
        print(f"FAIL fewer than {args.min} families")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
