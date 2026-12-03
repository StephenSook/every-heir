"""web/tests/fixtures/own-family-vectors.json: families entered one call at a time, then every
death settled in date order, with the Python engine's own results.

A family a user enters on the page can hold more than one death: the first holder's, then an
heir's who inherited and died later. The page settles each death that holds a share when it
happens, in date order, and stops at the first refusal. Each case here makes the same entry calls
on a fresh rules-only graph, settles the same deaths in the same order with the Python engine,
and reads the owners on the dates listed. Role names only: a test fixture, not evidence.

    uv run python -I web/tests/fixtures/own-family-vectors.py           # write the fixture
    uv run python -I web/tests/fixtures/own-family-vectors.py --check   # exit 1 if it is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from typing import Any

from everyheir.engine import Graph, Settlement
from everyheir.fromempty import replay
from everyheir.rules import REPO_ROOT, load_rules

OUT = REPO_ROOT / "web" / "tests" / "fixtures" / "own-family-vectors.json"
NOTE = (
    "Test fixture, not evidence. Role-named families entered one call at a time into a copy of"
    " data/rules-only.rl, then every death that holds a share settled in date order. Each"
    " expect is the Python engine's own output in release mode."
)
ALIVE = "2012-01-01"


def person(
    id: str,
    name: str,
    *,
    died: str | None = None,
    alive: str | None = None,
    sex: str | None = None,
    election: str | None = None,
):
    args: dict[str, Any] = {"id": id, "name": name}
    if died:
        args["died"] = [died, died]
    if alive:
        args["alive_on"] = alive
    if sex:
        args["sex"] = sex
    if election:
        args["spouse_election"] = election
    return {"call": "add_person", "args": args}


def child(c: str, p: str):
    return {"call": "add_child", "args": {"child": c, "parent": p}}


HOLDING = {
    "call": "add_holding",
    "args": {"person": "x", "tract": "tract", "tract_name": "the home place", "num": 1, "den": 1},
}

CASES: dict[str, dict[str, Any]] = {
    # The first holder dies, then a child who inherited dies leaving two grandchildren.
    "three_generations": {
        "entries": [
            person("x", "first holder", died="2001-03-01", sex="M"),
            HOLDING,
            person("a", "child a", alive=ALIVE),
            child("a", "x"),
            person("b", "child b", died="2005-06-01"),
            child("b", "x"),
            person("b1", "grandchild b1", alive=ALIVE),
            child("b1", "b"),
            person("b2", "grandchild b2", alive=ALIVE),
            child("b2", "b"),
        ],
        "dates": ["2001-03-01", "2005-06-01"],
    },
    # A child who died before the first holder holds nothing, so that death is not settled.
    "heir_died_first": {
        "entries": [
            person("x", "first holder", died="2001-03-01", sex="M"),
            HOLDING,
            person("a", "child a", alive=ALIVE),
            child("a", "x"),
            person("c", "child c", died="1999-01-01"),
            child("c", "x"),
        ],
        "dates": ["2001-03-01"],
    },
    # A child and that child's own child die on the same day: who outlived whom is unclear.
    "same_day_heirs": {
        "entries": [
            person("x", "first holder", died="2001-03-01", sex="M"),
            HOLDING,
            person("a", "child a", alive=ALIVE),
            child("a", "x"),
            person("b", "child b", died="2005-06-01"),
            child("b", "x"),
            person("b1", "grandchild b1", died="2005-06-01"),
            child("b1", "b"),
        ],
        # After the refused death the share stays with child b, whose estate is not worked out.
        "dates": ["2001-03-01", "2005-06-01"],
    },
    # A death in 2026 settles under the era that starts in 2022.
    "death_in_2026": {
        "entries": [
            person("x", "first holder", died="2026-06-01", sex="M"),
            HOLDING,
            person("a", "child a", alive="2026-12-31"),
            child("a", "x"),
            person("b", "child b", alive="2026-12-31"),
            child("b", "x"),
        ],
        "dates": ["2026-06-01"],
    },
    # The first holder's 2026 death settles. The rule book has no era for a death on 2027-01-01,
    # so child b's death is refused and b's share stays with b, whose estate is not worked out.
    "death_on_2027_01_01": {
        "entries": [
            person("x", "first holder", died="2026-06-01", sex="M"),
            HOLDING,
            person("a", "child a", alive="2027-06-01"),
            child("a", "x"),
            person("b", "child b", died="2027-01-01"),
            child("b", "x"),
            person("b1", "grandchild b1", alive="2027-06-01"),
            child("b1", "b"),
        ],
        "dates": ["2026-06-01", "2027-01-01"],
    },
    # Six child lines in 1983: the widow's floor of 1/5 beats a child's part of 1/7, and her
    # share cites the clause that sets the one-fifth.
    "widows_floor_1983": {
        "entries": [
            person("x", "first holder", died="1983-06-01", sex="M"),
            HOLDING,
            person("w", "widow", alive="1990-01-01", sex="F"),
            {"call": "add_marriage", "args": {"a": "x", "b": "w"}},
            *[
                entry
                for n in range(1, 7)
                for entry in (
                    person(f"c{n}", f"child {n}", alive="1990-01-01"),
                    child(f"c{n}", "x"),
                )
            ],
        ],
        "dates": ["1983-06-01"],
    },
    # Five child lines in 1990: the spouse's floor of 1/4 beats a child's part of 1/6. The 1985
    # era quotes the one-fourth inside its spouse-and-descendants sentence, so the share cites it.
    "spouses_floor_1990": {
        "entries": [
            person("x", "first holder", died="1990-06-01", sex="M"),
            HOLDING,
            person("w", "spouse", alive="1995-01-01", sex="F"),
            {"call": "add_marriage", "args": {"a": "x", "b": "w"}},
            *[
                entry
                for n in range(1, 6)
                for entry in (
                    person(f"c{n}", f"child {n}", alive="1995-01-01"),
                    child(f"c{n}", "x"),
                )
            ],
        ],
        "dates": ["1990-06-01"],
    },
    # A 1950 widow who took dower: she has no share of the fee, and the settled death says the
    # land is subject to her dower.
    "widows_dower_1950": {
        "entries": [
            person("x", "first holder", died="1950-06-01", sex="M", election="dower"),
            HOLDING,
            person("w", "widow", alive="1955-01-01", sex="F"),
            {"call": "add_marriage", "args": {"a": "x", "b": "w"}},
            person("c", "child", alive="1955-01-01"),
            child("c", "x"),
        ],
        "dates": ["1950-06-01"],
    },
}


def settle_in_order(
    graph: Graph,
    entries: list[dict[str, Any]],
    quotes: dict[str, dict[str, str]],
    assumptions: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Settle each death that holds a share when it happens, in date order; stop at a refusal.
    Each settled share's quote id goes into quotes, keyed by the death and then the heir, and
    each settled death's assumption lines go into assumptions, in the engine's order."""
    holders = {e["args"]["person"] for e in entries if e["call"] == "add_holding"}
    deaths = sorted(
        (e["args"]["died"][0], e["args"]["died"][1], e["args"]["id"])
        for e in entries
        if e["call"] == "add_person" and e["args"].get("died")
    )
    received: set[str] = set()
    settled: list[dict[str, Any]] = []
    for _, _, x in deaths:
        if x not in holders and x not in received:
            continue
        got = graph.settle(x)
        if not isinstance(got, Settlement):
            settled.append({"person": x, "refused_codes": [r.code for r in got.reasons]})
            break
        shares = {s.heir: f"{s.num}/{s.den}" for s in got.shares}
        received.update(shares)
        settled.append({"person": x, "era": got.era_id, "shares": dict(sorted(shares.items()))})
        quotes[x] = {s.heir: s.quote_id for s in sorted(got.shares, key=lambda s: s.heir)}
        assumptions[x] = list(got.assumptions)
    return settled


def document() -> dict[str, Any]:
    book = load_rules()
    cases = {}
    for name, case in CASES.items():
        graph = Graph.new(book=book)
        try:
            entered = replay(graph, case["entries"])
            if any(result != {"ok": True} for result in entered):
                raise SystemExit(f"{name}: an entry call was refused: {entered}")
            quotes: dict[str, dict[str, str]] = {}
            assumptions: dict[str, list[str]] = {}
            settled = settle_in_order(graph, case["entries"], quotes, assumptions)
            owners = {}
            for as_of in case["dates"]:
                held = graph.holdings("tract", date.fromisoformat(as_of))
                owners[as_of] = {
                    h.owner: f"{h.num}/{h.den}" for h in sorted(held.owners, key=lambda h: h.owner)
                }
        finally:
            graph.close()
        cases[name] = {
            "entries": case["entries"],
            "settled": settled,
            "owners": owners,
            "quotes": quotes,
            "assumptions": assumptions,
        }
    return {
        "note": NOTE,
        "label": "test fixture, not evidence",
        "mode": "release",
        "rules_sha256": book.sha256,
        "cases": cases,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args(argv)
    text = json.dumps(document(), indent=2, ensure_ascii=False) + "\n"
    if args.check:
        current = OUT.is_file() and OUT.read_text(encoding="utf-8") == text
        print(f"{OUT.name} is current" if current else f"{OUT.name} is stale")
        return 0 if current else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
