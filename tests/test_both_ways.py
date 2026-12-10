"""Both answers to a stopped death's one question (src/everyheir/both_ways.py): what the page's stop
card shows side by side. vectors/both-ways.json pins them for the page's port."""

from __future__ import annotations

import json
from typing import Any

from everyheir import both_ways
from everyheir.engine import Reason, Refusal
from everyheir.families import build_graph, load_family
from everyheir.rules import REPO_ROOT, load_rules

DOC = json.loads((REPO_ROOT / both_ways.VECTORS).read_text(encoding="utf-8"))
BY_ID = {v["id"]: v for v in DOC["vectors"]}


def branches(vector_id: str) -> dict[str, dict[str, Any]]:
    return {b["answer"]: b["expect"] for b in BY_ID[vector_id]["branches"]}


def owners(expect: dict[str, Any]) -> list[str]:
    return [
        f"{o['owner']} {o['num']}/{o['den']}" for rows in expect["holdings"].values() for o in rows
    ]


def test_the_vectors_are_current() -> None:
    assert both_ways.main(["--check"]) == 0


def test_only_one_reason_with_two_answers_gets_both_ways() -> None:
    """Brittain's widow's election and Payton's one child are each one question. Bell's five
    children and Hughes's three are several, and Jones's daughter's husband is under a widow-only
    rule, so they have none."""
    stopped = {
        (f["family"], s["death"]): s["both_ways"] for f in DOC["families"] for s in f["stopped"]
    }
    assert stopped == {
        ("bell-v-carter", "mary-a-carter"): False,
        ("brittain-bros-v-davis", "jw-davis"): True,
        ("hughes-v-heard", "tiskie-lindsey"): False,
        ("jones-v-alexander", "nunnally-daughter"): False,
        ("payton-v-johnson", "james-payton-sr"): True,
    }
    assert len(DOC["families"]) == 9


def test_each_answer_settles_brittain_and_payton() -> None:
    brittain = branches("brittain-bros-v-davis/jw-davis")
    assert owners(brittain["child_part"]).count("mary-h-davis-widow 1/5") == 1
    assert sorted(owners(brittain["dower"])) == sorted(
        f"{child} 1/6"
        for child in (
            "davis-daughter-1",
            "davis-daughter-2",
            "davis-daughter-3",
            "davis-daughter-4",
            "jc-davis",
            "wt-davis-petitioner",
        )
    )
    assert [r["reason"] for r in brittain["dower"]["left_out"]] == ["took_dower"]
    payton = BY_ID["payton-v-johnson/james-payton-sr"]
    # The day after his last possible death day, and the day before his first.
    assert [b["change"] for b in payton["branches"]] == [
        {"kind": "move_dates", "id": "payton-other-child", "alive_on": "1942-01-01"},
        {"kind": "move_dates", "id": "payton-other-child", "died": ["1940-12-31", "1940-12-31"]},
    ]
    found = branches("payton-v-johnson/james-payton-sr")
    assert owners(found["outlived"]) == [
        "payton-jr 1/3",
        "payton-other-child 1/3",
        "rena-payton 1/3",
    ]
    assert owners(found["died_first"]) == ["payton-jr 1/2", "rena-payton 1/2"]
    for expect in branches("brittain-bros-v-davis/jw-davis").values():
        assert expect["committed"] is True
        assert [(d["settled"], d["codes"]) for d in expect["deaths"]] == [(True, [])]
    # Either way James Payton, Sr.'s death settles, and Rena Payton, now an heir, has her 1950
    # death tried in date order. Her heirs aren't covered, so it refuses with its own reason and
    # stops Payton, Jr.'s 1970 death after it.
    for expect in found.values():
        assert expect["committed"] is True
        assert [(d["person"], d["settled"], d["codes"]) for d in expect["deaths"]] == [
            ("james-payton-sr", True, []),
            ("rena-payton", False, ["no_heirs_in_scope"]),
            ("payton-jr", False, ["earlier_death_refused"]),
        ]


def test_dower_leaves_the_widows_later_death_nothing_to_settle() -> None:
    """Reed without J. J. Reed's election: a child's part gives the record's eight owners, and
    dower gives J. C. Reed the land, so Rachel Norman Reed's 1920 death holds nothing and isn't
    settled at all."""
    vector = BY_ID["reed-v-norman/jj-reed"]
    assert [(d["person"], d["codes"]) for d in vector["record"]] == [
        ("jj-reed", ["election_unknown"]),
        ("rachel-norman-reed", ["earlier_death_refused"]),
    ]
    found = branches("reed-v-norman/jj-reed")
    assert "jc-reed 5/8" in owners(found["child_part"])
    assert len(owners(found["child_part"])) == 8
    assert owners(found["dower"]) == ["jc-reed 1/1"]
    assert [d["person"] for d in found["dower"]["deaths"]] == ["jj-reed"]


def test_a_death_stopped_for_two_reasons_has_no_question() -> None:
    raw = load_family(REPO_ROOT / "families" / "brittain-bros-v-davis.json")
    graph = build_graph(raw, load_rules())
    try:
        two = Refusal(
            "jw-davis", (Reason("election_unknown", "a"), Reason("election_unknown", "b"))
        )
        assert both_ways.question(graph, "jw-davis", two) is None
        other = Refusal("jw-davis", (Reason("two_spouses", "a"),))
        assert both_ways.question(graph, "jw-davis", other) is None
    finally:
        graph.close()
