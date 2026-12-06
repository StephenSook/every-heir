"""What would settle the rest when a death is refused (everyheir.to_settle): the first refused
death, the facts it needs or why no fact you can add settles it, and the owners' shares it holds
on the date, read from cypher/holdings.cypher's rows. Deaths the replay never reached wait on
it."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest

from everyheir import cli, export
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT
from everyheir.to_settle import lines, to_settle

WIDOW_1940 = (date(1940, 3, 1), date(1940, 3, 1))
LATER = (date(1945, 6, 1), date(1945, 6, 1))
ALIVE = date(1950, 1, 1)


def holdings_output(capsys: pytest.CaptureFixture[str], family: str, asof: str) -> list[str]:
    assert cli.main(["holdings", "--family", family, "--asof", asof]) == 1
    return capsys.readouterr().out.splitlines()


def test_brittain_needs_one_fact_and_it_holds_the_whole_tract(
    capsys: pytest.CaptureFixture[str],
) -> None:
    out = holdings_output(capsys, "brittain-bros-v-davis", "1930-01-01")
    assert (
        "To settle the rest: the death of J. W. Davis needs 1 fact (the widow's election)."
        " It holds 1 of 1 owners' shares, the whole of davis-half-interest."
    ) in out


def test_jones_leads_with_why_no_fact_settles_it(capsys: pytest.CaptureFixture[str]) -> None:
    out = holdings_output(capsys, "jones-v-alexander", "1952-02-18")
    assert (
        "No fact you can add settles the death of a daughter of Mollie Nunnally (the wife who"
        " died in 1950): this era's rule covers widows only, and this spouse is not recorded as"
        " one. It holds 1 of 3 owners' shares, 1/3 of polk-county-land."
    ) in out


def test_bell_needs_five_facts_together(capsys: pytest.CaptureFixture[str]) -> None:
    out = holdings_output(capsys, "bell-v-carter", "1911-09-07")
    assert (
        "To settle the rest: the death of Mary A. Carter needs 5 facts together (whether each"
        " of 5 people outlived Mary A. Carter). It holds 1 of 1 owners' shares, the whole of"
        " carter-152-acres."
    ) in out


def test_a_settled_family_prints_no_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["holdings", "--family", "reed-v-norman", "--asof", "1923-01-27"]) == 0
    out = capsys.readouterr().out
    assert "To settle the rest" not in out and "No fact you can add" not in out


def two_holders() -> tuple[Graph, dict[str, Any]]:
    """Two first holders of half a tract each. The first death listed is a 1940 widow's estate
    whose election the record doesn't give, so it refuses; the second is never replayed."""
    g = Graph.new()
    g.add_person("a", "holder A", died=WIDOW_1940, sex="M")
    g.add_person("s", "spouse of A", alive_on=ALIVE, sex="F")
    g.add_marriage("a", "s")
    for i in (1, 2):
        g.add_person(f"c{i}", f"child {i} of A", alive_on=ALIVE)
        g.add_child(f"c{i}", "a")
    g.add_person("b", "holder B", died=LATER, sex="F")
    g.add_person("d", "child of B", alive_on=ALIVE)
    g.add_child("d", "b")
    g.add_holding("a", "t", "the tract", 1, 2)
    g.add_holding("b", "t", "the tract", 1, 2)
    raw = {
        "people": [
            {"id": "a", "name": "holder A", "died": ["1940-03-01", "1940-03-01"]},
            {"id": "b", "name": "holder B", "died": ["1945-06-01", "1945-06-01"]},
        ],
        "holdings": [{"person": "a", "tract": "t"}, {"person": "b", "tract": "t"}],
        "deaths": ["a", "b"],
    }
    return g, raw


def test_a_later_holder_waits_on_the_refused_death() -> None:
    g, raw = two_holders()
    try:
        results = export.settle_in_order(g, raw)
        assert [(p, r is None) for p, r in results] == [("a", False), ("b", True)]
        found = to_settle(g, raw, results, date(1946, 1, 1))
        assert found is not None
        assert (found.death.person, found.owners, found.of_owners) == ("a", 1, 2)
        assert lines(found) == [
            "To settle the rest: the death of holder A needs 1 fact (the widow's election)."
            " It holds 1 of 2 owners' shares, 1/2 of t.",
            "Waiting on the death of holder A: the estate of holder B, 1/2 of t.",
        ]
        # Before B's death, B is an owner like any other, not one waiting.
        early = to_settle(g, raw, results, date(1941, 1, 1))
        assert early is not None and early.waiting == ()
        assert (early.owners, early.of_owners) == (1, 2)
        # Before A's death nothing is refused yet.
        assert to_settle(g, raw, results, date(1939, 1, 1)) is None
    finally:
        g.close()


def test_the_export_carries_what_would_settle_the_rest() -> None:
    doc = json.loads((REPO_ROOT / "data/export/brittain-bros-v-davis.json").read_text())
    assert doc["to_settle"] == {
        "as_of": "1920-02-24",
        "death": "jw-davis",
        "codes": ["election_unknown"],
        "addable": True,
        "facts": ["the widow's election"],
        "fact_count": 1,
        "why_not": None,
        "owners": 1,
        "of_owners": 1,
        "holds": [{"tract": "davis-half-interest", "num": "1", "den": "1"}],
        "waiting": [],
        "lines": [
            "To settle the rest: the death of J. W. Davis needs 1 fact (the widow's election)."
            " It holds 1 of 1 owners' shares, the whole of davis-half-interest."
        ],
    }
    jones = json.loads((REPO_ROOT / "data/export/jones-v-alexander.json").read_text())
    assert jones["to_settle"]["addable"] is False
    assert (jones["to_settle"]["owners"], jones["to_settle"]["of_owners"]) == (1, 3)
    reed = json.loads((REPO_ROOT / "data/export/reed-v-norman.json").read_text())
    assert "to_settle" not in reed
