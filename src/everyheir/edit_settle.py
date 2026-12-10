"""Edit, then settle again what the edit may have unblocked: the sequence a client runs when a
person adds the fact a stopped death needs.

Graph.edit keeps its contract: it replays only the deaths settled before it, commits, and leaves
the rest as they were. This step comes after it. A death the edit's replay settled is reported
with that settlement, since it is committed. The deaths the edit left unsettled settle in date
order under court_check.settle_listed's rules: a death whose person holds nothing yet waits, and
the first refusal among them stops the unsettled deaths after it (None, never replayed). That
includes a recorded death the file never listed because the person held nothing when they died
in the record: an edit can make them an heir, and then their death settles like any other. A
death the file leaves out although the person held a share in the record stays out, as before.

    uv run python -m everyheir.edit_settle --write    # write vectors/edit-settle.json
    uv run python -m everyheir.edit_settle --check    # exit 1 unless it's current

The vectors pin the sequence for the page's port, on real court families.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from everyheir import court_check as cc
from everyheir.cypher import query
from everyheir.engine import EditResult, Graph, Refusal, Settlement
from everyheir.export import deaths_of
from everyheir.families import load_family
from everyheir.rules import REPO_ROOT, load_rules

VECTORS = Path("vectors/edit-settle.json")

# Who held a share in the record as it was replayed, for each graph, taken before the first edit
# this step makes on it. Whether a death the file leaves out may settle depends on these, never on
# an earlier edit: an edit that moved a holder's death and one that moved it back leave the record
# as it was.
_RECORD_HOLDERS: WeakKeyDictionary[Any, frozenset[str]] = WeakKeyDictionary()


@dataclass(frozen=True)
class EditSettled:
    edit: EditResult
    # Every listed death's outcome after the edit, in the order settle_listed gives them: a
    # Settlement, a Refusal, or None for a death a refusal before it kept from being replayed.
    # Empty when the edit didn't commit.
    results: tuple[tuple[str, Settlement | Refusal | None], ...]


def _holders(first: set[str], passed: list[tuple[str, str]]) -> set[str]:
    """The first holders, then each heir of a decedent who holds a share, until none is added."""
    holders = set(first)
    grew = True
    while grew:
        grew = False
        for decedent, heir in passed:
            if decedent in holders and heir not in holders:
                holders.add(heir)
                grew = True
    return holders


def edit_then_settle(graph: Graph, raw: dict[str, Any], change: dict[str, Any]) -> EditSettled:
    """Apply one edit; if it commits, settle the recorded deaths it left unsettled, in order."""
    if graph not in _RECORD_HOLDERS:
        # Every share the record's settled deaths passed, read before any edit clears them.
        passed = [
            (row["start"], row["end"])
            for row in graph.query(query("store_relationships"))
            if row["type"] == "PASSED_TO"
        ]
        _RECORD_HOLDERS[graph] = frozenset(_holders(cc.first_holders(raw), passed))
    in_record = _RECORD_HOLDERS[graph]
    edit = graph.edit(change)
    if not edit.committed:
        return EditSettled(edit, ())
    replayed = {s.decedent: s for s in edit.settlements}
    # The edit already committed its replay, so each death it settled is reported settled
    # wherever it falls in the file. Only the deaths it left unsettled follow settle_listed's
    # rules: a death whose person holds nothing yet waits, and the first refusal among them
    # stops the rest.
    # Holders as settle_listed builds them: the first holders, then a replayed settlement's
    # heirs only where that decedent holds a share. A death the edit left holding nothing still
    # replays, and its heirs get no land from it. The passes repeat until nothing is added, so a
    # child replayed before the parent who passes it land still passes it on.
    holders = _holders(
        cc.first_holders(raw),
        [(s.decedent, share.heir) for s in edit.settlements for share in s.shares],
    )
    out: list[tuple[str, Settlement | Refusal | None]] = []
    waiting: list[str] = []
    blocked = False
    listed = set(raw["deaths"])
    # Every recorded death in date order (deaths.cypher, the order the edit replayed in), less
    # an unlisted one whose person held a share in the record, then any listed death the edit
    # left without a date, which refuses as before.
    dated = [row["id"] for row in graph.query(query("deaths"))]
    walk = [p for p in dated if p in listed or p in replayed or p not in in_record]
    walk += [p for p in raw["deaths"] if p not in dated]

    def settle_one(person: str) -> None:
        nonlocal blocked
        result = graph.settle(person)
        out.append((person, result))
        if isinstance(result, Refusal):
            blocked = True
        else:
            holders.update(share.heir for share in result.shares)

    for person in walk:
        if person in replayed:
            out.append((person, replayed[person]))
            continue
        if blocked:
            # An unlisted death of someone who holds nothing had nothing to settle.
            if person in listed or person in holders:
                out.append((person, None))
            continue
        if person not in holders:
            waiting.append(person)
            continue
        settle_one(person)
        while not blocked and (ready := next((p for p in waiting if p in holders), None)):
            waiting.remove(ready)
            settle_one(ready)
    return EditSettled(edit, tuple(out))


# Each case: a court family as the release replay leaves it, one edit, and a date to read the
# holdings on. Payton's and Brittain's stops are the ones the page's stop card asks to fix.
CASES: tuple[dict[str, Any], ...] = (
    {
        "id": "payton-the-other-child-known-alive-settles-james-payton-sr",
        "family": "payton-v-johnson",
        "change": {"kind": "move_dates", "id": "payton-other-child", "alive_on": "1950-01-01"},
        "as_of": "1949-12-31",
    },
    {
        "id": "brittain-the-widows-election-settles-jw-davis",
        "family": "brittain-bros-v-davis",
        "change": {"kind": "record_election", "id": "jw-davis", "election": "child_part"},
        "as_of": "1930-01-01",
    },
    {
        "id": "bell-one-of-five-children-dated-still-refuses",
        "family": "bell-v-carter",
        "change": {"kind": "move_dates", "id": "james-t-carter", "alive_on": "1911-09-07"},
        "as_of": "1911-09-07",
    },
    {
        "id": "reed-an-edit-with-nothing-left-to-settle",
        "family": "reed-v-norman",
        "change": {"kind": "move_dates", "id": "jc-reed", "alive_on": "1924-01-01"},
        "as_of": "1920-12-31",
    },
    {
        "id": "brittain-an-election-that-isnt-one-is-refused",
        "family": "brittain-bros-v-davis",
        "change": {"kind": "record_election", "id": "jw-davis", "election": "none"},
        "as_of": "1930-01-01",
    },
    {
        "id": "reed-an-unlisted-death-the-edit-makes-an-heir-settles",
        "family": "reed-v-norman",
        "change": {
            "kind": "move_dates",
            "id": "rachel-norman-reed",
            "died": ["1900-01-01", "1900-01-01"],
        },
        "as_of": "1920-12-31",
    },
    # Sequences of edits, each made on the graph the one before it left, as the page's Edit family
    # makes them. Every step's deaths are pinned.
    {
        "id": "payton-a-second-date-change-keeps-the-refusal-the-first-found",
        "family": "payton-v-johnson",
        "changes": [
            {"kind": "move_dates", "id": "payton-other-child", "alive_on": "1950-01-01"},
            {"kind": "move_dates", "id": "payton-other-child", "alive_on": "1951-01-01"},
        ],
        "as_of": "1949-12-31",
    },
    {
        # The child is a test fixture: the record names no child of Gigger's husband.
        "id": "gigger-a-left-out-death-stays-out-after-its-date-moves-and-returns",
        "family": "gigger-v-white",
        "changes": [
            {
                "kind": "add_person",
                "id": "gigger-husband-child",
                "name": "Child (test fixture)",
                "born": ["1970-01-01", "1970-01-01"],
                "alive_on": "2001-01-01",
            },
            {
                "kind": "add_child",
                "child": "gigger-husband-child",
                "parent": "gigger-husband",
                "eligible": "yes",
            },
            {"kind": "move_dates", "id": "gigger-husband", "died": ["1987-01-01", "1987-01-01"]},
            {"kind": "move_dates", "id": "gigger-husband", "died": ["1994-01-01", "1994-12-31"]},
        ],
        "as_of": "2001-01-01",
    },
)


def _holdings(graph: Graph, raw: dict[str, Any], as_of: date) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for tract in sorted({h["tract"] for h in raw["holdings"]}):
        held = graph.holdings(tract, as_of)
        out[tract] = [
            {
                "owner": h.owner,
                "num": str(h.num),
                "den": str(h.den),
                "died_unsettled": h.died_unsettled,
            }
            for h in held.owners
        ]
    return out


def vector(case: dict[str, Any], root: Path = REPO_ROOT) -> dict[str, Any]:
    raw = load_family(root / "families" / f"{case['family']}.json", root)
    graph, _ = cc.replay(raw, load_rules(root), development=False)
    try:
        expect: dict[str, Any]
        if "changes" in case:
            steps = []
            for change in case["changes"]:
                step = edit_then_settle(graph, raw, change)
                steps.append(
                    {
                        "committed": step.edit.committed,
                        "deaths": deaths_of(list(step.results), graph),
                    }
                )
            expect = {"steps": steps}
        else:
            done = edit_then_settle(graph, raw, case["change"])
            expect = {"committed": done.edit.committed}
            if not done.edit.committed:
                expect["edit_codes"] = list(done.edit.codes)
            expect["deaths"] = deaths_of(list(done.results), graph)
        expect["holdings"] = _holdings(graph, raw, date.fromisoformat(case["as_of"]))
    finally:
        graph.close()
    return {**case, "expect": expect}


NOTE = (
    "Test fixtures, not evidence. Written by uv run python -m everyheir.edit_settle --write: each"
    " court family as the release replay leaves it, one Graph.edit, then every listed death the"
    " edit left unsettled settled again in the file's order (court_check.settle_listed). A death"
    " already settled keeps its settlement. deaths has the export's shape (export.deaths_of)."
    " holdings are read on as_of after the step. An edit that doesn't commit settles nothing."
)


def render(root: Path = REPO_ROOT) -> str:
    doc = {"note": NOTE, "vectors": [vector(case, root) for case in CASES]}
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help=f"write {VECTORS}")
    mode.add_argument("--check", action="store_true", help=f"exit 1 unless {VECTORS} is current")
    args = parser.parse_args(argv)
    text = render()
    path = REPO_ROOT / VECTORS
    if args.write:
        path.write_text(text, encoding="utf-8")
        print(f"wrote {VECTORS.as_posix()}")
        return 0
    if not path.is_file() or path.read_text(encoding="utf-8") != text:
        print(f"{VECTORS.as_posix()} is stale: run with --write", file=sys.stderr)
        return 1
    print(f"{VECTORS.as_posix()} is current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
