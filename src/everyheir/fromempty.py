"""vectors/from-empty.json: a family entered one call at a time into the rules-only store.

A client starts its own family from a copy of data/rules-only.rl, opened for writing, and makes
the same calls in the same order. The vector pins every call's result, including the calls the
engine refuses (the graph is left as it was), the settlement and the owners on two dates. A
settle_all run then settles the rest in cypher/deaths.cypher's order, where two children who die
on the same day come by name, not by id, and stops at the first refusal. One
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
# Two children who die on the same day, after their parent. Their ids run the other way from their
# names, so a run in id order would settle a different death first than a run in name order.
PARENT_DEATH = ["2008-03-01", "2008-03-01"]
SAME_DAY = ["2012-06-01", "2012-06-01"]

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
    {
        "call": "add_person",
        "args": {"id": "p", "name": "decedent 2", "died": PARENT_DEATH, "sex": "F"},
    },
    {
        "call": "add_holding",
        "args": {"person": "p", "tract": "mill", "tract_name": "the mill lot", "num": 1, "den": 1},
    },
    # Entered first, with the lower id: child 4 leaves a child, so its death can settle.
    {"call": "add_person", "args": {"id": "c3", "name": "child 4", "died": SAME_DAY}},
    {"call": "add_child", "args": {"child": "c3", "parent": "p"}},
    {"call": "add_person", "args": {"id": "g2", "name": "grandchild 2", "alive_on": ALIVE}},
    {"call": "add_child", "args": {"child": "g2", "parent": "c3"}},
    # Child 3 leaves no one, so its death is refused. It comes first by name.
    {"call": "add_person", "args": {"id": "c4", "name": "child 3", "died": SAME_DAY}},
    {"call": "add_child", "args": {"child": "c4", "parent": "p"}},
    {"call": "holdings", "args": {"tract": "home", "as_of": "2009-01-01"}},
    {"call": "settle", "args": {"decedent": "x"}},
    {"call": "holdings", "args": {"tract": "home", "as_of": "2015-01-01"}},
    {"call": "settle_all", "args": {}},
    {"call": "holdings", "args": {"tract": "mill", "as_of": "2015-01-01"}},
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


def _settled(got: Settlement) -> dict[str, Any]:
    shares = {s.heir: _fraction(s.num, s.den) for s in got.shares}
    return {"era": got.era_id, "shares": dict(sorted(shares.items()))}


def settle_all(graph: Graph) -> dict[str, Any]:
    """Settle every unsettled death in cypher/deaths.cypher's order, as an entered family does on
    the page and the phones, and stop at the first refusal. A death of someone who holds no share
    yet waits, and settles as soon as a settlement gives them one. One that never gets a share is
    left out."""
    holders = {
        row["start"] if row["type"] == "HELD" else row["end"]
        for row in graph.query(query("store_relationships"))
        if row["type"] in ("HELD", "PASSED_TO")
    }
    settled: list[dict[str, Any]] = []
    waiting: list[str] = []

    def one(person: str) -> dict[str, Any] | None:
        got = graph.settle(person)
        if not isinstance(got, Settlement):
            codes = [r.code for r in got.reasons]
            return {"refused_codes": codes, "death": person, "settled": settled}
        settled.append({"person": person, **_settled(got)})
        holders.update(s.heir for s in got.shares)
        return None

    for death in graph.query(query("deaths")):
        if death["settled"]:
            continue
        if death["id"] not in holders:
            waiting.append(death["id"])
            continue
        if (stopped := one(death["id"])) is not None:
            return stopped
        while ready := next((w for w in waiting if w in holders), None):
            waiting.remove(ready)
            if (stopped := one(ready)) is not None:
                return stopped
    return {"settled": settled}


def _one(graph: Graph, step: dict[str, Any]) -> dict[str, Any]:
    call, a = step["call"], step["args"]
    if call == "settle_all":
        return settle_all(graph)
    if call == "settle":
        got = graph.settle(a["decedent"])
        if isinstance(got, Settlement):
            return _settled(got)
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
