"""The CLI's "took nothing" lines for every settled death in the court families, for the web's
parity test.

    uv run python -I web/scripts/left-out-lines.py > web/tests/fixtures/left-out.json
    uv run python -I web/scripts/left-out-lines.py --check

Each line is cut from the CLI's own death block (everyheir.cli._death_block): the lines it prints
for Graph.left_out, between the shares and the assumptions. The web builds the same lines from
cypher/left_out.cypher in its worker, and web/src/engine/left-out.test.ts checks them word for word.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "web" / "tests" / "fixtures" / "left-out.json"


def lines() -> dict[str, dict[str, list[str]]]:
    from everyheir import cli
    from everyheir.engine import Settlement
    from everyheir.export import settle_in_order
    from everyheir.families import build_graph, load_family
    from everyheir.rules import load_rules

    book = load_rules()
    families = sorted(
        p for p in (ROOT / "families").glob("*.json") if not p.name.startswith("held-out")
    )
    found: dict[str, dict[str, list[str]]] = {}
    for path in families:
        raw = load_family(path)
        graph = build_graph(raw, book)
        try:
            deaths: dict[str, list[str]] = {}
            for person, result in settle_in_order(graph, raw):
                if not isinstance(result, Settlement):
                    continue
                left = graph.left_out(person)
                block = cli._death_block(raw, person, result, None, left)
                start = len(cli._death_block(raw, person, result, None, [])) - len(
                    result.assumptions
                )
                deaths[person] = [line.strip() for line in block[start : start + len(left)]]
            found[path.stem] = deaths
        finally:
            graph.close()
    return found


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Print the CLI's took-nothing lines for every settled court death as JSON."
    )
    parser.add_argument(
        "--check", action="store_true", help="fail if the committed fixture differs"
    )
    args = parser.parse_args()
    text = json.dumps(lines(), indent=2, ensure_ascii=False) + "\n"
    if not args.check:
        sys.stdout.write(text)
        return 0
    if FIXTURE.read_text(encoding="utf-8") != text:
        print(
            f"{FIXTURE.relative_to(ROOT)} is stale: rerun web/scripts/left-out-lines.py",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
