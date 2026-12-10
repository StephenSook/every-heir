"""Edit, then settle again (src/everyheir/edit_settle.py): what the page runs when a person adds
the fact a stopped death needs. vectors/edit-settle.json pins it for the page's port."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest

from everyheir import court_check as cc
from everyheir import edit_settle
from everyheir.engine import EditResult, Graph, Reason, Refusal, Settlement, Share
from everyheir.families import load_family
from everyheir.rules import REPO_ROOT, load_rules

DOC = json.loads((REPO_ROOT / edit_settle.VECTORS).read_text(encoding="utf-8"))
BY_ID = {v["id"]: v for v in DOC["vectors"]}


def replayed(family: str) -> tuple[Graph, dict[str, Any]]:
    raw = load_family(REPO_ROOT / "families" / f"{family}.json")
    graph, _ = cc.replay(raw, load_rules(), development=False)
    return graph, raw


def test_the_vectors_are_current() -> None:
    assert edit_settle.main(["--check"]) == 0
    assert [v["id"] for v in DOC["vectors"]] == [c["id"] for c in edit_settle.CASES]


def test_the_page_fixes_settle_the_stopped_deaths() -> None:
    """Payton's other child known alive, and Brittain's widow's election, each settle the death
    the stop card names, and the shares leave it."""
    for case, death in (
        ("payton-the-other-child-known-alive-settles-james-payton-sr", "james-payton-sr"),
        ("brittain-the-widows-election-settles-jw-davis", "jw-davis"),
    ):
        expect = BY_ID[case]["expect"]
        assert expect["committed"] is True
        (row,) = [d for d in expect["deaths"] if d["person"] == death]
        assert row["settled"] is True and row["codes"] == []
        owners = [o for rows in expect["holdings"].values() for o in rows]
        assert death not in {o["owner"] for o in owners}
        assert not any(o["died_unsettled"] for o in owners)


def test_a_still_stopped_death_gets_fresh_reasons() -> None:
    """Dating one of Bell's five children leaves four unknown, so the death refuses again,
    with one reason fewer and a message and a fix for each."""
    expect = BY_ID["bell-one-of-five-children-dated-still-refuses"]["expect"]
    (death,) = expect["deaths"]
    assert death["settled"] is False
    assert death["codes"] == ["survivorship_unclear"] * 4
    assert len(death["messages"]) == len(death["fixes"]) == 4
    assert not any("James T. Carter" in m for m in death["messages"])


def test_a_refused_edit_settles_nothing_and_changes_no_holding() -> None:
    expect = BY_ID["brittain-an-election-that-isnt-one-is-refused"]["expect"]
    assert (expect["committed"], expect["edit_codes"], expect["deaths"]) == (
        False,
        ["bad_value"],
        [],
    )
    graph, raw = replayed("brittain-bros-v-davis")
    try:
        before = edit_settle._holdings(graph, raw, date.fromisoformat("1930-01-01"))
    finally:
        graph.close()
    assert expect["holdings"] == before


def test_a_death_already_settled_keeps_its_settlement(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reed's deaths were all settled before the edit. The step settles none of them again: it
    reuses what the edit's replay gave."""
    graph, raw = replayed("reed-v-norman")
    try:
        called: list[str] = []
        real = graph.settle

        def counted(person: str) -> Settlement | Refusal:
            called.append(person)
            return real(person)

        monkeypatch.setattr(graph, "settle", counted)
        done = edit_settle.edit_then_settle(
            graph, raw, {"kind": "move_dates", "id": "jc-reed", "alive_on": "1924-01-01"}
        )
        assert done.edit.committed and called == []
        assert [p for p, r in done.results if isinstance(r, Settlement)] == raw["deaths"]
    finally:
        graph.close()


def test_a_recorded_death_the_edit_gives_a_share_settles_too() -> None:
    """Moving Rachel Norman Reed's death to 1900 makes her daughter Elizabeth, who died in 1902,
    an heir. Elizabeth's death is recorded but the file never listed it, since in the record she
    died holding nothing. After the edit it settles in date order, so her share passes to her
    five children instead of staying in her unsettled estate."""
    graph, raw = replayed("reed-v-norman")
    try:
        done = edit_settle.edit_then_settle(
            graph,
            raw,
            {
                "kind": "move_dates",
                "id": "rachel-norman-reed",
                "died": ["1900-01-01", "1900-01-01"],
            },
        )
        assert done.edit.committed
        assert [p for p, _ in done.results] == [*raw["deaths"], "elizabeth-norman-reed"]
        assert all(isinstance(r, Settlement) for _, r in done.results)
        (owners,) = edit_settle._holdings(graph, raw, date(1920, 12, 31)).values()
    finally:
        graph.close()
    shares = {o["owner"]: f"{o['num']}/{o['den']}" for o in owners}
    assert "elizabeth-norman-reed" not in shares
    assert not any(o["died_unsettled"] for o in owners)
    assert [shares[f"grandchild-{n}"] for n in range(1, 6)] == ["1/40"] * 5


def test_a_death_the_file_leaves_out_while_the_person_held_a_share_stays_out() -> None:
    """Gigger's husband held a share in the record, and the file lists no settlement of his 1994
    death. An edit that gives him nothing new leaves his death as the record leaves it."""
    graph, raw = replayed("gigger-v-white")
    try:
        done = edit_settle.edit_then_settle(
            graph, raw, {"kind": "move_dates", "id": "gigger-son", "alive_on": "2002-01-01"}
        )
    finally:
        graph.close()
    assert done.edit.committed
    assert [p for p, _ in done.results] == raw["deaths"]
    assert "gigger-husband" in done.edit.unsettled


def test_the_first_refusal_stops_the_deaths_after_it() -> None:
    """settle_listed's rule holds after an edit too: a death listed after a refused one isn't
    replayed."""
    graph, raw = replayed("bell-v-carter")
    try:
        done = edit_settle.edit_then_settle(
            graph,
            {**raw, "deaths": [*raw["deaths"], "laura-e-carter"]},
            {"kind": "move_dates", "id": "james-t-carter", "alive_on": "1911-09-07"},
        )
    finally:
        graph.close()
    assert isinstance(done.results[0][1], Refusal)
    assert all(result is None for _, result in done.results[1:])


class StandIn:
    """A graph whose edit replays B and C (B now passes a share to A), and A then refuses."""

    def __init__(self) -> None:
        self.settled: list[str] = []

    @staticmethod
    def settlement(decedent: str, heirs: list[str]) -> Settlement:
        shares = tuple(Share(h, h, 1, len(heirs), "q", "q", "u") for h in heirs)
        return Settlement(decedent, "era", "era", shares, (), True)

    def edit(self, change: dict[str, Any]) -> EditResult:
        return EditResult(
            True,
            settlements=(self.settlement("b", ["a"]), self.settlement("c", ["d"])),
            unsettled=("a",),
        )

    def settle(self, person: str) -> Settlement | Refusal:
        self.settled.append(person)
        return Refusal(person, (Reason("survivorship_unclear", "unclear"),))

    def query(self, cypher: str, **params: Any) -> list[dict[str, Any]]:
        # No store records any dates, so the step walks the file's listed deaths in order.
        return []


def test_a_death_the_edit_settled_is_reported_settled_after_a_refusal() -> None:
    """C was settled before the edit and the edit's replay committed it, so it is reported
    settled even though A, listed before it, refuses: only the deaths left unsettled stop."""
    raw = {"deaths": ["b", "a", "c"], "holdings": [{"person": "b"}, {"person": "c"}]}
    graph = StandIn()
    done = edit_settle.edit_then_settle(graph, raw, {"kind": "move_dates"})  # type: ignore[arg-type]
    kinds = [(p, type(r).__name__) for p, r in done.results]
    assert kinds == [("b", "Settlement"), ("a", "Refusal"), ("c", "Settlement")]
    assert graph.settled == ["a"]


class Redirected(StandIn):
    """B's death replays after an edit moved its land away, so B holds nothing and its heir C
    gets no land; D is a first holder."""

    def edit(self, change: dict[str, Any]) -> EditResult:
        return EditResult(True, settlements=(self.settlement("b", ["c"]),), unsettled=("c", "d"))

    def settle(self, person: str) -> Settlement | Refusal:
        self.settled.append(person)
        if person == "d":
            return self.settlement("d", ["e"])
        return Refusal(person, (Reason("survivorship_unclear", "unclear"),))


def test_a_replayed_death_that_holds_nothing_gives_its_heirs_no_share() -> None:
    """C waits, since no land reaches it through B, so its refusal can't block D."""
    raw = {"deaths": ["b", "c", "d"], "holdings": [{"person": "d"}]}
    graph = Redirected()
    done = edit_settle.edit_then_settle(graph, raw, {"kind": "move_dates"})  # type: ignore[arg-type]
    kinds = [(p, type(r).__name__) for p, r in done.results]
    assert kinds == [("b", "Settlement"), ("d", "Settlement")]
    assert graph.settled == ["d"]


class ChildFirst(StandIn):
    """The edit replays a child's death (C, heirs E) before its parent's (B, heirs C): C's
    death range starts before B's. B is a first holder, so land reaches C and then E."""

    def edit(self, change: dict[str, Any]) -> EditResult:
        return EditResult(
            True,
            settlements=(self.settlement("c", ["e"]), self.settlement("b", ["c"])),
            unsettled=("e",),
        )

    def settle(self, person: str) -> Settlement | Refusal:
        self.settled.append(person)
        return self.settlement(person, ["f"])


def test_a_child_replayed_before_its_parent_still_passes_the_land_on() -> None:
    """E holds through C, whose settlement came first in the replay. A single pass in replay
    order would miss it and leave E's death waiting."""
    raw = {"deaths": ["c", "b", "e"], "holdings": [{"person": "b"}]}
    graph = ChildFirst()
    done = edit_settle.edit_then_settle(graph, raw, {"kind": "move_dates"})  # type: ignore[arg-type]
    assert [p for p, _ in done.results] == ["c", "b", "e"]
    assert graph.settled == ["e"]
