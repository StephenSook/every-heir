"""Edit semantics: an edit after a death has settled commits only if its guard passes and every
death settled before it still settles after the replay. The committed vectors in
vectors/edits.json pin the behaviour for any client; they are test fixtures, not evidence."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest

from everyheir.engine import EditResult, Graph, Settlement
from everyheir.rules import REPO_ROOT

VECTORS = json.loads((REPO_ROOT / "vectors" / "edits.json").read_text(encoding="utf-8"))
# The election edits live apart, since the phone apps read edits.json and offer no election edit.
ELECTIONS = json.loads((REPO_ROOT / "vectors" / "edit-elections.json").read_text(encoding="utf-8"))
EVERYTHING = (
    "MATCH (n) OPTIONAL MATCH (n)-[r]->(m) "
    "RETURN labels(n) AS labels, properties(n) AS node, type(r) AS type, "
    "properties(r) AS edge, coalesce(m.id, '') AS to"
)


def store(g: Graph) -> list[str]:
    return sorted(repr(sorted(row.items())) for row in g.query(EVERYTHING))


def span(value: list[str] | None) -> tuple[date, date] | None:
    return None if value is None else (date.fromisoformat(value[0]), date.fromisoformat(value[1]))


def build(vector: dict[str, Any]) -> Graph:
    g = Graph.new()
    for p in vector["people"]:
        g.add_person(
            p["id"],
            p["name"],
            born=span(p.get("born")),
            died=span(p.get("died")),
            alive_on=date.fromisoformat(p["alive_on"]) if p.get("alive_on") else None,
            sex=p.get("sex"),
            spouse_election=p.get("spouse_election"),
        )
    for child, parent in vector["children"]:
        g.add_child(child, parent)
    for a, b in vector["marriages"]:
        g.add_marriage(a, b)
    for step in vector["settle"]:
        result = g.settle(step["death"])
        assert isinstance(result, Settlement) == step["settles"], (step, result)
    return g


def shares(result: EditResult) -> dict[str, dict[str, str]]:
    return {s.decedent: {h.heir: f"{h.num}/{h.den}" for h in s.shares} for s in result.settlements}


@pytest.mark.parametrize("vector", VECTORS["vectors"] + ELECTIONS["vectors"], ids=lambda v: v["id"])
def test_edit_vectors(vector: dict[str, Any]) -> None:
    g = build(vector)
    for step in vector["edits"]:
        before = store(g)
        result = g.edit(step["change"])
        want = step["expect"]
        assert result.committed == want["committed"], (step["change"], result)
        if want["committed"]:
            assert shares(result) == want["settled"]
            assert list(result.unsettled) == want["unsettled"]
        else:
            assert list(result.codes) == want["codes"]
            assert result.death == want["death"]
            assert store(g) == before


def test_the_vectors_cover_every_change_kind_and_both_outcomes() -> None:
    kinds = {e["change"]["kind"] for v in VECTORS["vectors"] for e in v["edits"]}
    outcomes = {e["expect"]["committed"] for v in VECTORS["vectors"] for e in v["edits"]}
    assert kinds >= {"add_person", "add_child", "move_dates"}
    assert set(VECTORS["change_kinds"]) >= kinds
    assert outcomes == {True, False}
    assert VECTORS["note"].startswith("Test fixtures, not evidence.")


def test_facts_stay_frozen_outside_an_edit() -> None:
    g = build(VECTORS["vectors"][0])
    with pytest.raises(Exception, match="facts_frozen"):
        g.add_person("c9", "child 9", alive_on=date(2012, 1, 1))


def test_an_edit_reports_the_refused_death_and_keeps_its_old_shares() -> None:
    g = build(VECTORS["vectors"][1])
    g.edit({"kind": "add_person", "id": "c2", "name": "child 2",
            "born": ["2010-04-01", "2010-06-30"], "alive_on": "2012-01-01"})  # fmt: skip
    result = g.edit({"kind": "add_child", "child": "c2", "parent": "x"})
    assert not result.committed and result.death == "x"
    assert "decedent" in result.message and "birth_unclear" in result.message
    assert g.query("MATCH (:Person {id: 'x'})-[p:PASSED_TO]->(h) RETURN h.id AS h") == [{"h": "c1"}]


def test_an_unknown_change_kind_is_refused_without_a_change() -> None:
    g = build(VECTORS["vectors"][0])
    before = store(g)
    result = g.edit({"kind": "rename", "id": "x"})
    assert not result.committed and result.codes == ("bad_value",)
    assert store(g) == before


def test_moving_dates_keeps_simultaneous_deaths_unordered() -> None:
    g = Graph.new(development=True)
    died = (date(2010, 5, 1), date(2010, 5, 1))
    g.add_person("x", "decedent", died=died)
    g.add_person("c1", "child 1", alive_on=date(2012, 1, 1))
    g.add_child("c1", "x")
    g.add_person("c2", "child 2", died=died)
    g.add_child("c2", "x")
    g.add_simultaneous_death("x", "c2")
    assert isinstance(g.settle("x"), Settlement)
    before = store(g)
    result = g.edit({"kind": "move_dates", "id": "c2", "died": ["2009-01-01", "2009-01-01"]})
    assert not result.committed and result.codes == ("deaths_ordered",)
    assert store(g) == before


def test_the_election_vectors_cover_both_kinds_and_stay_out_of_the_phones_file() -> None:
    kinds = {e["change"]["kind"] for v in ELECTIONS["vectors"] for e in v["edits"]}
    assert kinds == set(ELECTIONS["change_kinds"]) == {"record_election", "forget_election"}
    outcomes = {e["expect"]["committed"] for v in ELECTIONS["vectors"] for e in v["edits"]}
    assert outcomes == {True, False}
    assert not kinds & {e["change"]["kind"] for v in VECTORS["vectors"] for e in v["edits"]}
    assert ELECTIONS["note"].startswith("Test fixtures, not evidence.")
