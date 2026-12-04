"""web/tests/fixtures/own-family-vectors.json: families entered one call at a time, then every
death settled in date order, with the Python engine's own results.

A family a user enters on the page can hold more than one death: the first holder's, then an
heir's who inherited and died later. The page settles each death that holds a share when it
happens, in date order, and stops at the first refusal. Each case here makes the same entry calls
on a fresh rules-only graph, settles the same deaths in the same order with the Python engine,
and reads the owners on the dates listed. Role names only, except the court example, which
keeps the names from Reed v. Norman (1924): a test fixture, not evidence.

    uv run python -I web/tests/fixtures/own-family-vectors.py           # write the fixture
    uv run python -I web/tests/fixtures/own-family-vectors.py --check   # exit 1 if it is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from typing import Any

from everyheir.cypher import query
from everyheir.engine import Graph, Settlement
from everyheir.fromempty import replay
from everyheir.rules import REPO_ROOT, load_rules

OUT = REPO_ROOT / "web" / "tests" / "fixtures" / "own-family-vectors.json"
NOTE = (
    "Test fixture, not evidence. Role-named families, and the court example with the names from"
    " Reed v. Norman (1924), entered one call at a time into a fresh graph that holds the same"
    " rules as data/rules-only.rl, then every death that holds a share settled in date order."
    " Each expect is the Python engine's own output in release mode."
)
ALIVE = "2012-01-01"


def person(
    id: str,
    name: str,
    *,
    born: str | None = None,
    died: str | None = None,
    alive: str | None = None,
    sex: str | None = None,
    election: str | None = None,
):
    args: dict[str, Any] = {"id": id, "name": name}
    if born:
        args["born"] = [born, born]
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


def court_example() -> list[dict[str, Any]]:
    """The entries the court-example preset makes from the Reed export: the first holder, their
    tract, and their spouses and children. Each death keeps the range the record gives. The
    preset leaves the widow's election for the person to answer, and this answers it as the
    record does (child_part), so J. J. Reed's death can settle."""
    facts = json.loads((REPO_ROOT / "data" / "export" / "reed-v-norman.json").read_text())["facts"]
    people = {p["id"]: p for p in facts["people"]}
    held = facts["held"][0]
    holder = people[held["person"]]
    first = holder["id"]
    pairs = [(m["a"], m["b"]) for m in facts["married"]]
    spouses = [b if a == first else a for a, b in pairs if first in (a, b)]
    children = [c["child"] for c in facts["child_of"] if c["parent"] == first]
    args: dict[str, Any] = {
        "id": first,
        "name": holder["name"],
        "died": [holder["died_from"], holder["died_to"]],
    }
    if holder.get("spouse_election"):
        args["spouse_election"] = holder["spouse_election"]
    entries: list[dict[str, Any]] = [
        {"call": "add_person", "args": args},
        {
            "call": "add_holding",
            "args": {
                "person": first,
                "tract": "tract",
                "tract_name": next(t["name"] for t in facts["tracts"] if t["id"] == held["tract"]),
                "num": int(held["num"]),
                "den": int(held["den"]),
            },
        },
    ]
    for heir in dict.fromkeys(spouses + children):
        person = people[heir]
        args = {"id": heir, "name": person["name"]}
        if heir in spouses and person.get("sex"):
            args["sex"] = person["sex"]
        if person.get("died_from"):
            args["died"] = [person["died_from"], person["died_to"]]
        elif person.get("alive_on"):
            args["alive_on"] = person["alive_on"]
        entries.append({"call": "add_person", "args": args})
    entries += [{"call": "add_marriage", "args": {"a": first, "b": s}} for s in spouses]
    entries += [child(c, first) for c in children]
    return entries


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
    # A child whose death range starts before the parent's death but who is shown alive after
    # it comes first in date order, holding nothing yet. The child's death waits, settles once
    # the parent's death gives the child a share, and passes it to the grandchild. A date inside
    # the child's range is unclear, even with the child known alive then.
    "child_range_starts_first": {
        "entries": [
            person("x", "first holder", died="2010-06-01", sex="M"),
            HOLDING,
            {
                "call": "add_person",
                "args": {
                    "id": "c",
                    "name": "child",
                    "died": ["2010-01-01", "2012-12-31"],
                    "alive_on": "2011-01-01",
                },
            },
            child("c", "x"),
            person("g", "grandchild", alive="2013-01-01"),
            child("g", "c"),
        ],
        "dates": ["2013-01-01"],
        "unclear_dates": ["2011-06-01"],
    },
    # The court-example preset's family. Rachel Norman Reed died in 1920, day unknown, so a
    # date inside that year is unclear. After it, her share shows with her estate unsettled:
    # the preset enters no heirs of hers.
    "court_example_reed": {
        "entries": court_example(),
        "dates": ["1899-12-31", "1921-01-01"],
        "unclear_dates": ["1920-06-01"],
    },
    # The first holder's child takes the land, then dies. The child's spouse was born after that
    # death, so they can't have been married then: the settle refuses the child's death
    # (spouse_born_after) and the land stays with the child.
    "spouse_born_after": {
        "entries": [
            person("x", "first holder", died="2001-03-01", sex="M"),
            HOLDING,
            person("a", "child a", died="2010-01-01", sex="M"),
            child("a", "x"),
            person("s", "spouse of a", born="2011-01-01", alive=ALIVE, sex="F"),
            {"call": "add_marriage", "args": {"a": "a", "b": "s"}},
            person("g", "grandchild g", alive=ALIVE),
            child("g", "a"),
        ],
        "dates": ["2005-01-01"],
    },
}


def marriage(a: str, b: str):
    return {"call": "add_marriage", "args": {"a": a, "b": b}}


# Families where a marriage belongs to someone other than the first holder, or where an heir who
# dies has no marriage entered. The page's form takes a "Married to" person for each marriage.
SPOUSE_CASES: dict[str, dict[str, Any]] = {
    # The first holder's widow and one child.
    "holders_widow": {
        "entries": [
            person("x", "first holder", died="2001-03-01", sex="M"),
            HOLDING,
            person("w", "widow", alive=ALIVE, sex="F"),
            marriage("x", "w"),
            person("a", "child a", alive=ALIVE),
            child("a", "x"),
        ],
        "dates": ["2001-03-01"],
    },
    # A child inherits, then dies leaving a widow and a child of their own.
    "heirs_widow": {
        "entries": [
            person("x", "first holder", died="2001-03-01", sex="M"),
            HOLDING,
            person("b", "child b", died="2005-06-01", sex="M"),
            child("b", "x"),
            person("bw", "widow of child b", alive=ALIVE, sex="F"),
            marriage("b", "bw"),
            person("b1", "grandchild b1", alive=ALIVE),
            child("b1", "b"),
        ],
        "dates": ["2001-03-01", "2005-06-01"],
    },
    # The first holder's widow, and a child's widow after that child dies.
    "both_widows": {
        "entries": [
            person("x", "first holder", died="2001-03-01", sex="M"),
            HOLDING,
            person("w", "widow", alive=ALIVE, sex="F"),
            marriage("x", "w"),
            person("b", "child b", died="2005-06-01", sex="M"),
            child("b", "x"),
            person("bw", "widow of child b", alive=ALIVE, sex="F"),
            marriage("b", "bw"),
            person("b1", "grandchild b1", alive=ALIVE),
            child("b1", "b"),
        ],
        "dates": ["2001-03-01", "2005-06-01"],
    },
    # A child inherits and dies with no marriage entered: that death settles as if no spouse
    # survived, and the page says so on the worksheet.
    "heir_no_spouse_entered": {
        "entries": [
            person("x", "first holder", died="2001-03-01", sex="M"),
            HOLDING,
            person("b", "child b", died="2005-06-01", sex="M"),
            child("b", "x"),
            person("b1", "grandchild b1", alive=ALIVE),
            child("b1", "b"),
        ],
        "dates": ["2001-03-01", "2005-06-01"],
    },
}


def settle_in_order(
    graph: Graph,
    entries: list[dict[str, Any]],
    quotes: dict[str, dict[str, str]],
    assumptions: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Settle each death that holds a share, in date order; stop at a refusal. A death of
    someone with no share yet waits, and settles once a settlement gives them one, as
    court_check.settle_listed does. Each settled share's quote id goes into quotes, keyed by the
    death and then the heir, and each settled death's assumption lines go into assumptions, in
    the engine's order."""
    holders = {e["args"]["person"] for e in entries if e["call"] == "add_holding"}
    deaths = sorted(
        (e["args"]["died"][0], e["args"]["died"][1], e["args"]["id"])
        for e in entries
        if e["call"] == "add_person" and e["args"].get("died")
    )
    settled: list[dict[str, Any]] = []
    waiting: list[str] = []

    def settle_one(x: str) -> bool:
        got = graph.settle(x)
        if not isinstance(got, Settlement):
            settled.append({"person": x, "refused_codes": [r.code for r in got.reasons]})
            return False
        shares = {s.heir: f"{s.num}/{s.den}" for s in got.shares}
        holders.update(shares)
        settled.append({"person": x, "era": got.era_id, "shares": dict(sorted(shares.items()))})
        quotes[x] = {s.heir: s.quote_id for s in sorted(got.shares, key=lambda s: s.heir)}
        assumptions[x] = list(got.assumptions)
        return True

    for _, _, x in deaths:
        if x not in holders:
            waiting.append(x)
            continue
        if not settle_one(x):
            return settled
        while ready := next((w for w in waiting if w in holders), None):
            waiting.remove(ready)
            if not settle_one(ready):
                return settled
    return settled


def run_case(book: Any, name: str, case: dict[str, Any]) -> dict[str, Any]:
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
        # A date inside someone's death range: whose death makes it unclear, by id.
        unclear = {
            as_of: [
                r["id"]
                for r in graph.query(
                    query("holdings_unclear"), tract="tract", as_of=date.fromisoformat(as_of)
                )
            ]
            for as_of in case.get("unclear_dates", [])
        }
    finally:
        graph.close()
    return {
        "entries": case["entries"],
        "settled": settled,
        "owners": owners,
        "quotes": quotes,
        "assumptions": assumptions,
        **({"unclear": unclear} if unclear else {}),
    }


def document() -> dict[str, Any]:
    book = load_rules()
    return {
        "note": NOTE,
        "label": "test fixture, not evidence",
        "mode": "release",
        "rules_sha256": book.sha256,
        "cases": {
            name: run_case(book, name, case) for name, case in {**CASES, **SPOUSE_CASES}.items()
        },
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
