"""Each answer to a stopped death's one open question, worked out by the engine.

    uv run python -m everyheir.both_ways --write    # write vectors/both-ways.json
    uv run python -m everyheir.both_ways --check    # exit 1 unless it's current

A death the record can't settle sometimes stops on one fact with two answers: the widow's
election (election_unknown), a child's part or dower, or whether one relative with no recorded
death outlived the person who died (survivorship_unclear), who either did or died first. For each
such death in the court families, each answer is entered as one edit and settled as a person
adding that fact settles it (edit_settle.edit_then_settle), on a fresh replay. A death stopped for
more than one reason, or for one reason about several people, has more than two answers, so it has
none here. The page's stop card shows the two answers side by side from the same edit, and its
parity test checks every branch against this file. These are what-ifs, not the record, and not
legal advice.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from everyheir import court_check as cc
from everyheir.cli import LEFT_OUT_WORDING
from everyheir.cypher import query
from everyheir.edit_settle import _holdings, edit_then_settle
from everyheir.engine import Graph, Refusal
from everyheir.export import deaths_of
from everyheir.families import build_graph, date_range, family_paths, load_family
from everyheir.rules import REPO_ROOT, RuleBook, load_rules

VECTORS = Path("vectors/both-ways.json")
# A test fixture, not a court record: Reed v. Norman with J. J. Reed's recorded election left out,
# the same death the README's stop card shows when the 1899 death is loaded into your own family.
# Taking dower there leaves the widow's own 1920 death holding nothing, so it tests a branch that
# changes which later deaths settle.
WITHOUT_ELECTION = ("reed-v-norman", "jj-reed")


def _day(value: date, days: int) -> str:
    return (value + timedelta(days=days)).isoformat()


def question(graph: Graph, person: str, refusal: Refusal) -> dict[str, Any] | None:
    """The two answers to a refused death's one open question, as the edits that enter them, or
    None. The widow's election: a child's part, then dower. Survival: the relative was alive the
    day after the death's last possible day, then died the day before its first."""
    if len(refusal.reasons) != 1:
        return None
    (reason,) = refusal.reasons
    spouses = graph.query(query("spouses"), x=person)
    if reason.code == "election_unknown":
        surviving = [row["id"] for row in spouses if row["status"] == "survives"]
        if len(surviving) != 1:
            return None
        elections = [
            {
                "answer": election,
                "change": {"kind": "record_election", "id": person, "election": election},
            }
            for election in ("child_part", "dower")
        ]
        return {"question": "election", "about": surviving[0], "answers": elections}
    if reason.code != "survivorship_unclear":
        return None
    kin = spouses + graph.query(query("descendants"), x=person)
    unclear = sorted({row["id"] for row in kin if row["status"] == "unclear"})
    if len(unclear) != 1:
        return None
    (other,) = unclear
    (died,) = graph.query(query("person_dates"), id=person)
    (dates,) = graph.query(query("person_dates"), id=other)
    if died["died_from"] is None or died["died_to"] is None or dates["died_from"] is not None:
        return None
    # The day before the first possible death day, where the relative's recorded dates allow it.
    before = died["died_from"] - timedelta(days=1)
    if any(dates[key] is not None and dates[key] > before for key in ("born_from", "alive_on")):
        return None
    answers = [
        {
            "answer": "outlived",
            "change": {"kind": "move_dates", "id": other, "alive_on": _day(died["died_to"], 1)},
        },
        {
            "answer": "died_first",
            "change": {"kind": "move_dates", "id": other, "died": [before.isoformat()] * 2},
        },
    ]
    return {"question": "survivorship", "about": other, "answers": answers}


def _last_death(raw: dict[str, Any]) -> date:
    """The last day of the family's last listed death, the day to_settle reads the land on."""
    spans = [date_range(p.get("died")) for p in raw["people"] if p["id"] in raw["deaths"]]
    return max(span[1] for span in spans if span is not None)


def _left_out(graph: Graph, person: str) -> list[dict[str, str]]:
    """Who took no share at the death, each with the CLI's line for them."""
    out = []
    for relative in graph.left_out(person):
        why = LEFT_OUT_WORDING[relative.reason].format(relative.detail)
        line = (
            f"{relative.name} {why}"
            if relative.reason == "took_dower"
            else f"took nothing: {relative.name} ({why})"
        )
        out.append({"person": relative.person, "reason": relative.reason, "line": line})
    return out


def _branch(raw: dict[str, Any], book: RuleBook, person: str, answer: dict[str, Any]) -> Any:
    graph, _ = cc.replay(raw, book, development=False)
    try:
        done = edit_then_settle(graph, raw, answer["change"])
        expect: dict[str, Any] = {"committed": done.edit.committed}
        if not done.edit.committed:
            expect["edit_codes"] = list(done.edit.codes)
        expect["deaths"] = deaths_of(list(done.results), graph)
        expect["holdings"] = _holdings(graph, raw, _last_death(raw))
        settled = any(d["person"] == person and d["settled"] for d in expect["deaths"])
        expect["left_out"] = _left_out(graph, person) if settled else []
    finally:
        graph.close()
    return {**answer, "expect": expect}


def _stopped(raw: dict[str, Any], book: RuleBook) -> list[tuple[str, dict[str, Any] | None]]:
    """Each death the replay refused, with its question where it has one."""
    graph = build_graph(raw, book)
    try:
        return [
            (person, question(graph, person, result))
            for person, result in cc.settle_listed(raw, graph.settle)
            if isinstance(result, Refusal)
        ]
    finally:
        graph.close()


def _vector(raw: dict[str, Any], book: RuleBook, person: str, asked: dict[str, Any]) -> Any:
    branches = [_branch(raw, book, person, answer) for answer in asked["answers"]]
    return {
        "id": f"{raw['id']}/{person}",
        "family": raw["id"],
        "death": person,
        "question": asked["question"],
        "about": asked["about"],
        "as_of": _last_death(raw).isoformat(),
        "branches": branches,
    }


def _without_election(book: RuleBook, root: Path) -> dict[str, Any]:
    family, person = WITHOUT_ELECTION
    raw = load_family(root / "families" / f"{family}.json", root)
    for entry in raw["people"]:
        if entry["id"] == person:
            entry["spouse_election"] = None
    graph = build_graph(raw, book)
    try:
        record = deaths_of(cc.settle_listed(raw, graph.settle), graph)
    finally:
        graph.close()
    asked = dict(_stopped(raw, book)).get(person)
    if asked is None:
        raise RuntimeError(f"{family} without {person}'s election has no question at {person}")
    return {**_vector(raw, book, person, asked), "without_election": person, "record": record}


NOTE = (
    "Test fixtures, not evidence. Written by uv run python -m everyheir.both_ways --write. families"
    " lists every court family's refused deaths and whether each stops on one question with two"
    " answers: the widow's election, or whether one relative with no recorded death outlived the"
    " person who died. Each vector enters each answer as one edit on a fresh replay and settles"
    " what it unblocked (edit_settle.edit_then_settle). deaths has the export's shape, holdings"
    " are read on the last day of the family's last listed death, and left_out names who took no"
    " share at the death. The fixture with without_election is Reed v. Norman with J. J. Reed's"
    " recorded election left out, and record is its replay. These are what-ifs, not the record."
)


def render(root: Path = REPO_ROOT) -> str:
    book = load_rules(root)
    families = []
    vectors = []
    for path in family_paths(root):
        raw = load_family(path, root)
        stopped = _stopped(raw, book)
        families.append(
            {
                "family": raw["id"],
                "stopped": [{"death": p, "both_ways": q is not None} for p, q in stopped],
            }
        )
        vectors += [_vector(raw, book, p, q) for p, q in stopped if q is not None]
    vectors.append(_without_election(book, root))
    doc = {"note": NOTE, "families": families, "vectors": vectors}
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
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
