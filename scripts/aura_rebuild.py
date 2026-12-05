"""Rebuild the court store from the graph exported out of Neo4j Aura, and check it's the same.

    python3 -I scripts/aura_rebuild.py [EXPORT_JSON]

results/aura-export-2026-12-05.json is what Aura's console downloaded ("Download JSON") after
running EXPORT_Q, read-only, on the instance that scripts/aura_seed.cypher loaded. For every
node it holds the id, the labels and each property with its value type (DATE values as ISO
strings), and for every relationship its endpoints, type and properties the same way. This
script, which needs only Python and the relate CLI:

1. turns the export into one CREATE statement with typed literals (`date('...')` for a DATE)
   and runs it into a fresh store in a temp folder,
2. runs EXPORT_Q on the committed store and on the rebuilt one, and checks that the export,
   the committed store and the rebuilt store hold the same nodes, labels, relationships and
   properties, each with its value type,
3. runs cypher/holdings.cypher on both stores for each date in DATES and checks the rows are
   the same, in the same order.

It exits 1 on any difference and deletes the temp folder. It isn't `relate pull`: pull needs the
instance's password, and this copy came out through the signed-in console instead.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "data" / "every-heir.rl"
EXPORT = ROOT / "results" / "aura-export-2026-12-05.json"
HOLDINGS = ROOT / "cypher" / "holdings.cypher"
TRACT = "reed-premises"
DATES = ("1920-12-31", "1923-01-27")
EXPORT_Q = (
    "CALL () { MATCH (n) RETURN collect({id: n.id, labels: labels(n), props: [k IN keys(n) |"
    " {k: k, t: valueType(n[k]), v: CASE WHEN valueType(n[k]) STARTS WITH 'DATE'"
    " THEN toString(n[k]) ELSE n[k] END}]}) AS nodes } "
    "CALL () { MATCH (a)-[r]->(b) RETURN collect({from: a.id, type: type(r), to: b.id,"
    " props: [k IN keys(r) | {k: k, t: valueType(r[k]), v: CASE WHEN valueType(r[k])"
    " STARTS WITH 'DATE' THEN toString(r[k]) ELSE r[k] END}]}) AS rels } "
    "RETURN size(nodes) AS node_count, size(rels) AS rel_count, nodes, rels"
)

type Graph = tuple[list[Any], list[Any]]


class Differs(Exception):
    """The export, the committed store and the rebuilt store don't agree."""


def literal(kind: str, value: Any) -> str:
    """A Cypher literal for a value of the given valueType()."""
    if kind.startswith("DATE"):
        return f"date('{value}')"
    if kind.startswith("LIST"):
        inner = kind[kind.index("<") + 1 : kind.rindex(">")] if "<" in kind else "NOTHING"
        return "[" + ", ".join(literal(inner, item) for item in value) + "]"
    if kind.startswith("STRING"):
        escaped = (
            value.replace("\\", "\\\\")
            .replace("'", "\\'")
            .replace("\n", "\\n")
            .replace("\r", "\\r")
        )
        return f"'{escaped}'"
    if kind.startswith("BOOLEAN"):
        return "true" if value else "false"
    if kind.startswith("INTEGER"):
        return str(int(value))
    raise Differs(f"the export holds a value type this script doesn't write: {kind}")


def name(key: str) -> str:
    return key if key.isidentifier() and key.isascii() else f"`{key}`"


def props(items: list[dict[str, Any]]) -> str:
    return ", ".join(f"{name(p['k'])}: {literal(p['t'], p['v'])}" for p in items)


def create_statement(export: dict[str, Any]) -> str:
    """One CREATE that writes every node and relationship of the export."""
    index = {node["id"]: i for i, node in enumerate(export["nodes"])}
    parts = []
    for i, node in enumerate(export["nodes"]):
        labels = "".join(f":{name(label)}" for label in node["labels"])
        parts.append(f"(n{i}{labels} {{{props(node['props'])}}})")
    for rel in export["rels"]:
        a, b = index[rel["from"]], index[rel["to"]]
        parts.append(f"(n{a})-[:{name(rel['type'])} {{{props(rel['props'])}}}]->(n{b})")
    return "CREATE " + ",\n".join(parts)


def relate(store: Path, statement: str, *params: str, write: bool = False) -> list[dict[str, Any]]:
    args = ["relate", "--database", str(store), "--mode", "jsonl", "--max-rows", "0"]
    args += [] if write else ["--read-only"]
    for param in params:
        args += ["--param", param]
    env = {**os.environ, "DO_NOT_TRACK": "1", "RELATE_AGENT_MODE": "0"}
    done = subprocess.run([*args, statement], capture_output=True, text=True, env=env, timeout=600)
    if done.returncode != 0:
        raise Differs(
            f"relate exited {done.returncode} on {store.name}: {done.stderr.strip()[:300]}"
        )
    return [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]


def graph(export: dict[str, Any]) -> Graph:
    """Nodes and relationships as sorted tuples, each property with its value type."""

    def typed(items: list[dict[str, Any]]) -> tuple[Any, ...]:
        return tuple(sorted((p["k"], p["t"], json.dumps(p["v"], sort_keys=True)) for p in items))

    nodes = sorted(
        (n["id"], tuple(sorted(n["labels"])), typed(n["props"])) for n in export["nodes"]
    )
    rels = sorted((r["from"], r["type"], r["to"], typed(r["props"])) for r in export["rels"])
    return nodes, rels


def holdings(store: Path, as_of: str) -> str:
    rows = relate(store, HOLDINGS.read_text(encoding="utf-8"), f"tract={TRACT}", f'as_of="{as_of}"')
    return "\n".join(json.dumps(row, separators=(",", ":")) for row in rows)


def check(export: dict[str, Any], committed: Path, work: Path) -> list[str]:
    rebuilt = work / "rebuilt.rl"
    relate(rebuilt, create_statement(export), write=True)
    aura, mine, again = (
        graph(export),
        graph(relate(committed, EXPORT_Q)[0]),
        graph(relate(rebuilt, EXPORT_Q)[0]),
    )
    if aura != mine:
        raise Differs("the Aura export and the committed store hold different graphs")
    if again != mine:
        raise Differs("the rebuilt store and the committed store hold different graphs")
    lines = [
        f"the Aura export, the committed store and the rebuilt store hold the same {len(mine[0])}"
        f" nodes and {len(mine[1])} relationships, each property with its value type",
    ]
    for as_of in DATES:
        want, got = holdings(committed, as_of), holdings(rebuilt, as_of)
        if got != want:
            raise Differs(f"the holdings rows on {as_of} differ between the stores")
        lines.append(f"holdings on {as_of}: {len(got.splitlines())} rows, the same on both stores")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument("export", nargs="?", type=Path, default=EXPORT, help="the Aura JSON")
    parser.add_argument("--store", type=Path, default=STORE, help="the store to compare with")
    args = parser.parse_args(argv)
    rows = json.loads(args.export.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or len(rows) != 1:
        print(f"aura_rebuild: {args.export} should hold one row from EXPORT_Q", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="every-heir-rebuild-") as tmp:
        try:
            lines = check(rows[0], args.store, Path(tmp))
        except Differs as error:
            print(f"FAIL: {error}")
            return 1
    for line in ["PASS: the graph copied out of Aura rebuilds the committed store's data", *lines]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
