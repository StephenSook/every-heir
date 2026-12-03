"""Write the phone cores' edit vectors by running the Python engine's Graph.edit.

Each edit case holds the change as the engine took it, every read the engine made for it in
order (the deaths list before and after, and the guard reads: person_dates, guard_dates,
guard_add_child, count_people, guard_add_marriage), the result of each death it settled again,
and its EditResult.
The families are the committed edit vectors (vectors/edits.json, run on the release rule book)
and small test families with role names that reach every guard code. It also writes
deaths_ordered over a grid of dates and Python's repr of the strings the engine quotes.

The holding cases are add_holding calls on families entered and not settled, as a client enters
its own family into the rules-only store: the reads the engine made (settled_count, then
count_people and tract_holders once the fraction passes and fits 64 bits) and what it did.
Numerators and denominators are written as decimal strings, as tract_holders returns them, so no
JSON reader rounds them.

Nothing here computes an expected value by hand: every expected field is the engine's output.

Run from the repo root:
  uv run python ios/EveryHeirCore/Tests/Vectors/make_edit_vectors.py \
      ios/EveryHeirCore/Tests/Vectors/edit-vectors.json
Add --check to compare with the committed file instead of writing it (exit 1 on a difference).
"""

from __future__ import annotations

import itertools
import json
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from make_core_vectors import Recording, jsonable

from everyheir.court_check import engine_sha256
from everyheir.cypher import query
from everyheir.engine import Refusal, Refused, Settlement, deaths_ordered
from everyheir.rules import RuleBook, load_rules

REPO = Path(__file__).resolve().parents[4]
EDIT_READS = (
    "deaths",
    "person_dates",
    "guard_dates",
    "guard_add_child",
    "count_people",
    "guard_add_marriage",
    "loop_path",
    "married_link_path",
)
HOLDING_READS = ("settled_count", "count_people", "tract_holders")


class EditRecording(Recording):
    """The engine's Graph, logging the edit's own reads and each death it settles again."""

    log: list[dict[str, Any]] | None = None
    logged: tuple[str, ...] = EDIT_READS

    def query(self, cypher: str, **params: Any) -> list[dict[str, Any]]:
        rows = super().query(cypher, **params)
        if self.log is not None:
            for name in self.logged:
                if cypher == query(name):
                    self.log.append(
                        {"read": name, "params": jsonable(params), "rows": jsonable(rows)}
                    )
        return rows

    def _settle(self, x: str) -> Settlement | Refusal:
        result = super()._settle(x)
        if self.log is not None:
            refused = (
                [{"code": r.code, "message": r.message} for r in result.reasons]
                if isinstance(result, Refusal)
                else None
            )
            self.log.append({"settle": x, "refused": refused})
        return result


def pair(value: list[str] | None) -> tuple[date, date] | None:
    return None if value is None else (date.fromisoformat(value[0]), date.fromisoformat(value[1]))


def build(book: RuleBook, vector: dict[str, Any], development: bool = False) -> EditRecording:
    """A family in the edits.json shape, entered and settled as the vector says."""
    graph = EditRecording.new(book=book, development=development)
    assert isinstance(graph, EditRecording)
    for p in vector["people"]:
        graph.add_person(
            p["id"],
            p["name"],
            born=pair(p.get("born")),
            died=pair(p.get("died")),
            alive_on=date.fromisoformat(p["alive_on"]) if p.get("alive_on") else None,
            sex=p.get("sex"),
            spouse_election=p.get("spouse_election"),
        )
    for child, parent in vector.get("children", []):
        graph.add_child(child, parent)
    for a, b in vector.get("marriages", []):
        graph.add_marriage(a, b)
    for a, b in vector.get("simultaneous", []):
        graph.add_simultaneous_death(a, b)
    for step in vector["settle"]:
        graph.settle(step["death"])
    return graph


def run(graph: EditRecording, family: str, change: dict[str, Any]) -> dict[str, Any]:
    graph.log = []
    result = graph.edit(change)
    log, graph.log = graph.log, None
    return {
        "family": family,
        "change": change,
        "reads": log,
        "result": {
            "committed": result.committed,
            "codes": list(result.codes),
            "message": result.message,
            "death": result.death,
            "replayed": [s.decedent for s in result.settlements],
            "unsettled": list(result.unsettled),
        },
    }


def person(pid: str, name: str, **facts: Any) -> dict[str, Any]:
    return {"id": pid, "name": name, **facts}


def test_families() -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """(family, changes) pairs that reach every guard code and both replay outcomes."""
    one_child = {
        "people": [
            person(
                "x", "decedent", born=["1930-01-01", "1930-12-31"], died=["2010-05-01"] * 2, sex="M"
            ),
            person("c1", "child 1", born=["1960-01-01", "1960-12-31"], alive_on="2012-01-01"),
        ],
        "children": [["c1", "x"]],
        "settle": [{"death": "x"}],
    }
    out: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []

    def add(fid: str, base: dict[str, Any], changes: list[dict[str, Any]]) -> None:
        out.append(({"id": fid, **base}, changes))

    add(
        "new-person-guards",
        one_child,
        [
            {"kind": "add_person", "id": "a", "name": "a", "born": ["1970-02-01", "1970-01-01"]},
            {"kind": "add_person", "id": "a", "name": "a", "died": ["2020-02-01", "2020-01-01"]},
            {
                "kind": "add_person",
                "id": "a",
                "name": "a",
                "born": ["1990-01-01"] * 2,
                "died": ["1980-01-01"] * 2,
            },
            {
                "kind": "add_person",
                "id": "a",
                "name": "a",
                "died": ["1980-01-01"] * 2,
                "alive_on": "1990-01-01",
            },
            {"kind": "add_person", "id": "a", "name": "a", "sex": "X"},
            {"kind": "add_person", "id": "a", "name": "a", "spouse_election": "maybe"},
            {"kind": "add_person", "id": "c1", "name": "again"},
            {"kind": "add_person", "id": "o'neil", "name": "o'neil", "alive_on": "2012-01-01"},
            {"kind": "add_person", "id": "o'neil", "name": "o'neil again"},
            {"kind": "rename", "id": "x", "name": "y"},
        ],
    )
    add(
        "child-guards",
        one_child,
        [
            {"kind": "add_child", "child": "nobody", "parent": "x"},
            {"kind": "add_child", "child": "x", "parent": "x"},
            {"kind": "add_child", "child": "x", "parent": "c1"},
            {"kind": "add_child", "child": "c1", "parent": "x"},
            {
                "kind": "add_person",
                "id": "old",
                "name": "old",
                "born": ["1900-01-01"] * 2,
                "alive_on": "2012-01-01",
            },
            {"kind": "add_child", "child": "old", "parent": "x"},
        ],
    )
    add(
        "marriage-guards",
        one_child,
        [
            {"kind": "add_marriage", "a": "x", "b": "x"},
            {"kind": "add_marriage", "a": "x", "b": "nobody"},
            {"kind": "add_person", "id": "w", "name": "widow", "sex": "F"},
            {"kind": "add_marriage", "a": "x", "b": "w"},
        ],
    )
    # A marriage inside one line of descent, refused at add_marriage: parent and child in both
    # orders, then a grandchild entered and linked first.
    add(
        "married-in-line-at-marriage",
        one_child,
        [
            {"kind": "add_marriage", "a": "x", "b": "c1"},
            {"kind": "add_marriage", "a": "c1", "b": "x"},
            {
                "kind": "add_person",
                "id": "g1",
                "name": "grandchild 1",
                "born": ["1985-01-01"] * 2,
                "alive_on": "2012-01-01",
                "sex": "F",
            },
            {"kind": "add_child", "child": "g1", "parent": "c1"},
            {"kind": "add_marriage", "a": "g1", "b": "x"},
        ],
    )
    # The same, refused at add_child: the spouse linked below or above the decedent.
    add(
        "married-in-line-at-link",
        {
            "people": [
                person("x", "decedent", born=["1930-01-01"] * 2, died=["2010-05-01"] * 2, sex="M"),
                person("s", "spouse", alive_on="2012-01-01", sex="F"),
                person("c1", "child 1", born=["1960-01-01"] * 2, alive_on="2012-01-01"),
            ],
            "children": [["c1", "x"]],
            "marriages": [["x", "s"]],
            "settle": [{"death": "x"}],
        },
        [
            {"kind": "add_child", "child": "s", "parent": "c1"},
            {"kind": "add_child", "child": "s", "parent": "x"},
            {"kind": "add_child", "child": "x", "parent": "s"},
        ],
    )
    # First cousins are not in one line: the marriage commits and x settles again with it.
    add(
        "cousins-still-marry",
        {
            "people": [
                person("gp", "grandparent", died=["2004-02-01"] * 2),
                person("px", "x's parent", died=["2004-02-01"] * 2),
                person("ps", "s's parent", died=["2004-02-01"] * 2),
                person("x", "decedent", died=["2010-05-01"] * 2, sex="M"),
                person("s", "spouse, a first cousin", alive_on="2016-01-01", sex="F"),
                person("k", "their child", alive_on="2016-01-01"),
            ],
            "children": [["px", "gp"], ["ps", "gp"], ["x", "px"], ["s", "ps"], ["k", "x"]],
            "settle": [{"death": "x"}],
        },
        [
            {"kind": "add_marriage", "a": "x", "b": "s"},
            {"kind": "add_child", "child": "k", "parent": "s"},
        ],
    )
    add(
        "date-guards",
        one_child,
        [
            {"kind": "move_dates", "id": "nobody", "died": ["2010-01-01"] * 2},
            {"kind": "move_dates", "id": "x", "born": ["1931-01-01", "1930-01-01"]},
            {"kind": "move_dates", "id": "x", "died": ["2011-01-01", "2010-01-01"]},
            {"kind": "move_dates", "id": "x", "born": ["2011-01-01"] * 2},
            {"kind": "move_dates", "id": "c1", "died": ["2011-01-01"] * 2},
            {"kind": "move_dates", "id": "x", "died": None},
            {"kind": "move_dates", "id": "c1", "born": ["1920-01-01", "1920-12-31"]},
            {"kind": "move_dates", "id": "x", "died": ["2010-06-01", "2010-06-30"]},
        ],
    )
    add(
        "together-guards",
        {
            "people": [
                person("h", "husband", born=["1920-01-01"] * 2, died=["1990-04-04"] * 2, sex="M"),
                person("w", "wife", born=["1922-01-01"] * 2, died=["1990-04-04"] * 2, sex="F"),
                person("c1", "child 1", born=["1950-01-01"] * 2, alive_on="2012-01-01"),
            ],
            "children": [["c1", "h"], ["c1", "w"]],
            "marriages": [["h", "w"]],
            "simultaneous": [["h", "w"]],
            "settle": [{"death": "h"}, {"death": "w"}],
        },
        [
            {"kind": "move_dates", "id": "h", "died": ["1991-01-01"] * 2},
            {"kind": "move_dates", "id": "h", "died": None},
            {"kind": "move_dates", "id": "h", "died": ["1990-04-01", "1990-04-30"]},
        ],
    )
    add(
        "the-later-death-stops-the-edit",
        {
            "people": [
                person("x", "decedent", born=["1930-01-01"] * 2, died=["2005-05-01"] * 2, sex="M"),
                person("c1", "child 1", born=["1960-01-01"] * 2, died=["2015-01-01"] * 2),
                person("g1", "grandchild 1", born=["1985-01-01"] * 2, alive_on="2016-01-01"),
            ],
            "children": [["c1", "x"], ["g1", "c1"]],
            "settle": [{"death": "x"}, {"death": "c1"}],
        },
        [
            {
                "kind": "add_person",
                "id": "g2",
                "name": "grandchild 2",
                "born": ["2014-06-01", "2015-06-01"],
            },
            {"kind": "add_child", "child": "g2", "parent": "c1"},
            {
                "kind": "add_person",
                "id": "g3",
                "name": "grandchild 3",
                "born": ["1988-01-01"] * 2,
                "alive_on": "2016-01-01",
            },
            {"kind": "add_child", "child": "g3", "parent": "c1"},
        ],
    )
    return out


def edit_cases() -> list[dict[str, Any]]:
    book = load_rules()
    committed = json.loads((REPO / "vectors" / "edits.json").read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = []
    for vector in committed["vectors"]:
        graph = build(book, vector)
        cases.extend(run(graph, vector["id"], step["change"]) for step in vector["edits"])
        graph.close()
    for vector, changes in test_families():
        graph = build(book, vector)
        cases.extend(run(graph, vector["id"], change) for change in changes)
        graph.close()
    return cases


def holding_case(
    graph: EditRecording, family: str, args: tuple[str, str, str, int, int]
) -> dict[str, Any]:
    """One add_holding call: its reads, in order, and what the engine did."""
    person, tract, tract_name, num, den = args
    graph.log, graph.logged = [], HOLDING_READS
    try:
        graph.add_holding(person, tract, tract_name, num, den)
        result: dict[str, Any] = {"ok": True}
    except Refused as refused:
        result = {"code": refused.code, "message": refused.message}
    log, graph.log, graph.logged = graph.log, None, EDIT_READS
    holding = {"person": person, "tract": tract, "tract_name": tract_name}
    return {
        "family": family,
        "holding": {**holding, "num": str(num), "den": str(den)},
        "reads": log,
        "result": result,
    }


def holding_cases() -> list[dict[str, Any]]:
    """add_holding on families entered and not settled, then once after a death settles.

    A part past a 64-bit store integer is refused as bad_value before any read, and a holder
    never entered as unknown_person, ahead of the duplicate and whole-tract checks.
    """
    book = load_rules()
    people = [
        person("x", "decedent", died=["2010-05-01"] * 2, sex="M"),
        person("c1", "child 1", alive_on="2012-01-01"),
        person("s", "spouse", alive_on="2012-01-01", sex="F"),
    ]
    top = 2**63 - 1
    families: list[tuple[str, dict[str, Any], list[tuple[str, str, str, int, int]]]] = [
        (
            "holding-whole-then-again",
            {"people": people, "children": [["c1", "x"]], "settle": []},
            [
                ("x", "home", "the home place", 1, 1),
                ("x", "home", "the home place", 1, 1),
                ("c1", "home", "the home place", 1, 2),
                ("c1", "lot", "the lot", 1, 1),
            ],
        ),
        (
            "holding-fractions",
            {"people": people, "children": [["c1", "x"]], "settle": []},
            [
                ("x", "t", "the tract", 0, 1),
                ("x", "t", "the tract", 3, 2),
                ("x", "t", "the tract", 1, 0),
                ("x", "t", "the tract", -1, 2),
                ("x", "t", "the tract", 1, 2),
                ("c1", "t", "the tract", 1, 3),
                ("s", "t", "the tract", 1, 3),
                ("s", "t", "the tract", 2, 12),
            ],
        ),
        (
            "holding-near-64-bits",
            {"people": people, "children": [["c1", "x"]], "settle": []},
            [
                ("x", "big", "the big tract", 1, top),
                ("c1", "big", "the big tract", top - 1, top),
                ("s", "big", "the big tract", 1, 2**62),
                ("s", "big2", "the second big tract", top, top),
                ("x", "far", "the far field", 1, top + 1),
                ("x", "far", "the far field", top + 1, top + 1),
                ("x", "far", "the far field", 1, 2**64 + 5),
            ],
        ),
        (
            "holding-unknown-holder",
            {"people": people, "children": [["c1", "x"]], "settle": []},
            [
                ("nobody", "home", "the home place", 1, 2),
                ("nobody", "home", "the home place", 0, 2),
                ("nobody", "home", "the home place", 1, top + 1),
                ("x", "home", "the home place", 1, 1),
                ("nobody", "home", "the home place", 1, 2),
                ("X", "home", "the home place", 1, 2),
            ],
        ),
        (
            "holding-after-settle",
            {"people": people, "children": [["c1", "x"]], "settle": [{"death": "x"}]},
            [("x", "home", "the home place", 1, 1)],
        ),
    ]
    cases: list[dict[str, Any]] = []
    for fid, vector, calls in families:
        graph = build(book, vector)
        cases.extend(holding_case(graph, fid, args) for args in calls)
        graph.close()
    return cases


def ordered_cases() -> list[dict[str, Any]]:
    days = [date(2000, 1, 1), date(2000, 6, 1), date(2001, 1, 1)]
    alive = [None, date(2000, 3, 1), date(2002, 1, 1)]
    spans = [(a, b) for a, b in itertools.product(days, days) if a <= b]
    sides = [(f, t, al) for (f, t), al in itertools.product(spans, alive)]
    return [
        {"a": jsonable(list(a)), "b": jsonable(list(b)), "ordered": deaths_ordered(a, b)}
        for a, b in itertools.product(sides, sides)
    ]


def repr_cases() -> list[dict[str, str]]:
    texts = ["c1", "o'neil", 'say "hi"', "both ' and \"", "back\\slash", "tab\tx", "new\nline"]
    texts += ["cr\rx", "\x01", "\x1f", "\x7f", "café", "日本", ""]
    return [{"text": t, "repr": repr(t)} for t in texts]


def main(argv: list[str]) -> int:
    out = Path(argv[1])
    check = "--check" in argv[2:]
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    data = {
        "generator": "ios/EveryHeirCore/Tests/Vectors/make_edit_vectors.py",
        "engine_sha256": engine_sha256(),
        "rules_sha256": load_rules().sha256,
        "edits": edit_cases(),
        "holdings": holding_cases(),
        "deaths_ordered": ordered_cases(),
        "repr": repr_cases(),
    }
    text = json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    if check:
        if out.read_text(encoding="utf-8") != text:
            print(f"{out} differs from the engine at {head.stdout.strip()}: regenerate it")
            return 1
        print(f"{out} matches the engine")
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out} ({len(text)} bytes) at {head.stdout.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
