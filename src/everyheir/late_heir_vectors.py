"""An example late heir under each dead person in each court export, for parity tests:
vectors/late-heirs.json.

    uv run python -m everyheir.late_heir_vectors            # write vectors/late-heirs.json
    uv run python -m everyheir.late_heir_vectors --check    # exit 1 if the committed file is stale

The page lets a reader add a child the record doesn't name under any dead person, as an edit
(web/src/engine/late-heir.ts). Each vector here is that edit for one dead person in one court
family: the child is born a year before the death, so it is born in time to inherit, and is
known alive on the latest date in the record, so it outlives every death in it. The edit runs
through Graph.edit on the family as the court record leaves it, in release mode, and the vector
holds the Python engine's result: refused with its codes, or committed with every replayed
share and the owners on that latest date. The page replays the same edit and must agree.

Test fixtures, not evidence: the late heir is made up, and nothing here is legal advice.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from everyheir import export
from everyheir.engine import EditResult, Graph
from everyheir.families import build_graph, family_paths, load_family
from everyheir.rules import REPO_ROOT, RuleBook, load_rules

OUT = REPO_ROOT / "vectors" / "late-heirs.json"
EXPORT_DIR = REPO_ROOT / "data" / "export"
NOT_FAMILIES = ("rules-only", "schema")
NAME = "Late heir (example)"
NOTE = (
    "Test fixtures, not evidence. For each dead person in each court export, an example child the"
    " record doesn't name is added under them, born a year before the death and alive on the"
    " latest date in the record, as the page's late-heir edit adds one. The edit runs through"
    " Graph.edit on the family as the court record leaves it, in release mode, and `expect` holds"
    " the Python engine's result. `record_holdings` are the owners on the same date before the"
    " edit. The late heir is made up. Not legal advice."
)


class VectorError(ValueError):
    """The vectors can't be written as described."""


def year_before(day: str) -> str:
    """The same month and day a year earlier; Feb 29 becomes Feb 28."""
    rest = "-02-28" if day[4:] == "-02-29" else day[4:]
    return f"{int(day[:4]) - 1:04d}{rest}"


def latest(facts: dict[str, Any]) -> str:
    """The latest born_to, died_to or alive_on of anyone in the record."""
    days = [d for p in facts["people"] for d in (p["born_to"], p["died_to"], p["alive_on"]) if d]
    return str(max(days))


def changes(facts: dict[str, Any], parent: str) -> list[dict[str, Any]] | None:
    """The page's two changes for a late heir under `parent`, or None when there is none to add:
    the parent isn't a dead person in the record, might be born after the child, or the child
    is already there."""
    found = [p for p in facts["people"] if p["id"] == parent]
    child = f"late-heir-{parent}"
    if not found or not found[0]["died_from"] or any(p["id"] == child for p in facts["people"]):
        return None
    born = year_before(found[0]["died_from"])
    if found[0]["born_to"] and found[0]["born_to"] > born:
        return None
    return [
        {
            "kind": "add_person",
            "id": child,
            "name": NAME,
            "born": [born, born],
            "alive_on": latest(facts),
        },
        {"kind": "add_child", "child": child, "parent": parent, "eligible": "yes"},
    ]


def settled_shares(result: EditResult) -> dict[str, dict[str, str]]:
    return {s.decedent: {h.heir: f"{h.num}/{h.den}" for h in s.shares} for s in result.settlements}


def check_unlinked(result: EditResult, record: dict[str, dict[str, str]]) -> None:
    """Graph.edit takes one change and the page's edit takes both at once. The child is entered
    first, linked to nobody, so that edit must commit and replay every settled death to the
    record's shares; then the link is the edit that counts, from the same state."""
    if not result.committed:
        raise VectorError(f"entering the unlinked child was refused: {result.codes}")
    if settled_shares(result) != record:
        raise VectorError("entering the unlinked child changed a settled share")


def owners(graph: Graph, tracts: list[str], day: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Each tract's owners on `day`, as data/export writes them, and anyone unclear then."""
    rows: list[dict[str, Any]] = []
    unclear: set[str] = set()
    for tract in tracts:
        held = graph.holdings(tract, date.fromisoformat(day))
        rows += [
            {
                "tract": tract,
                "owner": h.owner,
                "num": str(h.num),
                "den": str(h.den),
                "paths": h.paths,
                "died_unsettled": h.died_unsettled,
            }
            for h in held.owners
        ]
        unclear.update(held.unclear)
    return rows, sorted(unclear)


def exports() -> list[Path]:
    return sorted(p for p in EXPORT_DIR.glob("*.json") if p.stem not in NOT_FAMILIES)


def vector(raw: dict[str, Any], doc: dict[str, Any], parent: str, book: RuleBook) -> dict[str, Any]:
    facts = doc["facts"]
    edit = changes(facts, parent)
    if edit is None:
        raise VectorError(f"{doc['family_id']}: no late heir to add under {parent}")
    tracts = [t["id"] for t in facts["tracts"]]
    day = edit[0]["alive_on"]
    graph = build_graph(raw, book)
    try:
        deaths = export.replay(graph, raw)
        if deaths != doc["deaths"]:
            raise VectorError(f"{doc['family_id']}: the replay differs from its export")
        record = {
            d["person"]: {s["heir"]: f"{s['num']}/{s['den']}" for s in d["shares"]}
            for d in deaths
            if d["settled"]
        }
        before, _ = owners(graph, tracts, day)
        check_unlinked(graph.edit(edit[0]), record)
        result = graph.edit(edit[1])
        if result.committed:
            rows, unclear = owners(graph, tracts, day)
            expect: dict[str, Any] = {
                "committed": True,
                "settled": settled_shares(result),
                "unsettled": list(result.unsettled),
                "holdings": rows,
                "unclear": unclear,
            }
        else:
            expect = {"committed": False, "codes": list(result.codes), "death": result.death}
    finally:
        graph.close()
    return {
        "id": edit[0]["id"],
        "family": doc["family_id"],
        "parent": parent,
        "changes": edit,
        "record_holdings": before,
        "expect": expect,
    }


def generate(book: RuleBook) -> list[dict[str, Any]]:
    paths = {p.stem: p for p in family_paths(REPO_ROOT)}
    out = []
    for path in exports():
        doc = json.loads(path.read_text(encoding="utf-8"))
        raw = load_family(paths[doc["family_id"]], REPO_ROOT)
        for p in doc["facts"]["people"]:
            if changes(doc["facts"], p["id"]) is not None:
                out.append(vector(raw, doc, p["id"], book))
    return out


def render(book: RuleBook) -> str:
    doc = {"note": NOTE, "rules_sha256": book.sha256, "vectors": generate(book)}
    return json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m everyheir.late_heir_vectors")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args(argv)
    text = render(load_rules())
    if args.check:
        current = args.out.is_file() and args.out.read_text(encoding="utf-8") == text
        print(f"{args.out.name} is current" if current else f"{args.out.name} is stale")
        return 0 if current else 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {len(json.loads(text)['vectors'])} vectors to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
