"""vectors/from-empty.json: a family entered one call at a time into the rules-only store.

A client starts its own family from a copy of data/rules-only.rl, opened for writing, and makes
the same calls in the same order. The vector pins every call's result, including the calls the
engine refuses (the graph is left as it was), the settlement and the owners on two dates. One
refused holding has a denominator of 2**63, past what a 64-bit integer holds, so a client must
read that number without rounding it. The
family has role names only: a test fixture, not evidence. Expected values are the Python
engine's own output on a fresh rules-only graph.

    uv run python -m everyheir.fromempty           # write vectors/from-empty.json
    uv run python -m everyheir.fromempty --check   # exit 1 if it is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import date
from importlib.metadata import version
from typing import Any

from everyheir import court_check as cc
from everyheir.cypher import query
from everyheir.engine import Graph, Refused, Settlement
from everyheir.rules import REPO_ROOT, RuleBook, load_rules

OUT = REPO_ROOT / "vectors" / "from-empty.json"
LABEL = "test fixture, not evidence"
ROLES = frozenset({"decedent", "spouse", "child", "grandchild"})
NOTE = (
    "Test fixture, not evidence. A role-named family, not a real one, entered one call at a"
    " time into a fresh graph that holds the same rules as data/rules-only.rl, as a client does"
    " on a copy of that file. Each step's expect is the Python engine's own output in release"
    " mode."
)
DEATH = ["2010-05-01", "2010-05-01"]
EARLIER = ["2004-02-01", "2004-02-01"]
ALIVE = "2015-01-01"

STEPS: list[dict[str, Any]] = [
    {"call": "add_person", "args": {"id": "x", "name": "decedent", "died": DEATH, "sex": "M"}},
    {
        "call": "add_holding",
        "args": {
            "person": "x",
            "tract": "home",
            "tract_name": "the home place",
            "num": 1,
            "den": 1,
        },
    },
    # Refused: a denominator past 2**63 - 1, the most Relate can hold.
    {
        "call": "add_holding",
        "args": {
            "person": "x",
            "tract": "far",
            "tract_name": "the far field",
            "num": 1,
            "den": 2**63,
        },
    },
    # Refused: a holder who was never entered. The graph gains no tract.
    {
        "call": "add_holding",
        "args": {
            "person": "nobody",
            "tract": "far",
            "tract_name": "the far field",
            "num": 1,
            "den": 2,
        },
    },
    {"call": "add_person", "args": {"id": "s", "name": "spouse", "alive_on": ALIVE, "sex": "F"}},
    {"call": "add_marriage", "args": {"a": "x", "b": "s"}},
    {"call": "add_person", "args": {"id": "c1", "name": "child 1", "alive_on": ALIVE}},
    {"call": "add_child", "args": {"child": "c1", "parent": "x"}},
    {"call": "add_person", "args": {"id": "c2", "name": "child 2", "died": EARLIER}},
    {"call": "add_child", "args": {"child": "c2", "parent": "x"}},
    {"call": "add_person", "args": {"id": "g1", "name": "grandchild 1", "alive_on": ALIVE}},
    {"call": "add_child", "args": {"child": "g1", "parent": "c2"}},
    {"call": "add_marriage", "args": {"a": "x", "b": "c1"}},
    {"call": "holdings", "args": {"tract": "home", "as_of": "2009-01-01"}},
    {"call": "settle", "args": {"decedent": "x"}},
    {"call": "holdings", "args": {"tract": "home", "as_of": "2015-01-01"}},
]


def _span(value: list[str] | None) -> tuple[date, date] | None:
    return None if value is None else (date.fromisoformat(value[0]), date.fromisoformat(value[1]))


def _fraction(num: int, den: int) -> str:
    return f"{num}/{den}"


def _state(graph: Graph) -> list[str]:
    """Every node and relationship the graph holds, read with the store-comparison Cypher."""
    rows = graph.query(query("store_nodes")) + graph.query(query("store_relationships"))
    return sorted(repr(sorted(row.items())) for row in rows)


def _entry(graph: Graph, call: str, a: dict[str, Any]) -> Callable[[], None]:
    if call == "add_person":
        alive = a.get("alive_on")
        return lambda: graph.add_person(
            a["id"],
            a["name"],
            born=_span(a.get("born")),
            died=_span(a.get("died")),
            alive_on=date.fromisoformat(alive) if alive else None,
            sex=a.get("sex"),
            spouse_election=a.get("spouse_election"),
        )
    if call == "add_child":
        return lambda: graph.add_child(a["child"], a["parent"])
    if call == "add_marriage":
        return lambda: graph.add_marriage(a["a"], a["b"])
    if call == "add_holding":
        return lambda: graph.add_holding(
            a["person"], a["tract"], a["tract_name"], a["num"], a["den"]
        )
    raise ValueError(f"unknown call {call!r}")


def _one(graph: Graph, step: dict[str, Any]) -> dict[str, Any]:
    call, a = step["call"], step["args"]
    if call == "settle":
        got = graph.settle(a["decedent"])
        if isinstance(got, Settlement):
            shares = {s.heir: _fraction(s.num, s.den) for s in got.shares}
            return {"era": got.era_id, "shares": dict(sorted(shares.items()))}
        return {"refused_codes": [r.code for r in got.reasons]}
    if call == "holdings":
        held = graph.holdings(a["tract"], date.fromisoformat(a["as_of"]))
        owners = {h.owner: _fraction(h.num, h.den) for h in held.owners}
        return {"owners": dict(sorted(owners.items()))}
    before = _state(graph)
    try:
        _entry(graph, call, a)()
    except Refused as refused:
        return {"refused": refused.code, "unchanged": _state(graph) == before}
    return {"ok": True}


def replay(graph: Graph, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Make each step's call on the graph, in order, and return what each one gave."""
    return [_one(graph, step) for step in steps]


def document(book: RuleBook) -> dict[str, Any]:
    graph = Graph.new(book=book)
    try:
        got = replay(graph, STEPS)
    finally:
        graph.close()
    return {
        "note": NOTE,
        "label": LABEL,
        "store": "data/rules-only.rl",
        "mode": "release",
        "relate_version": version("relate-db"),
        "rules_sha256": book.sha256,
        "engine_sha256": cc.engine_sha256(),
        "steps": [{**step, "expect": expect} for step, expect in zip(STEPS, got, strict=True)],
    }


def render(book: RuleBook) -> str:
    return json.dumps(document(book), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m everyheir.fromempty")
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args(argv)
    text = render(load_rules())
    if args.check:
        current = OUT.is_file() and OUT.read_text(encoding="utf-8") == text
        print(f"{OUT.name} is current" if current else f"{OUT.name} is stale")
        return 0 if current else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
