"""Who owns the land on a given day, after several deaths are replayed in order."""

from __future__ import annotations

from contextlib import closing
from datetime import date
from fractions import Fraction

import pytest

from everyheir import export
from everyheir.engine import Graph, Holdings, Refused, Settlement
from everyheir.families import build_graph, load_family
from everyheir.rules import REPO_ROOT, load_rules

ALIVE = date(2020, 1, 1)


def owned(h: Holdings) -> dict[str, Fraction]:
    return {o.owner: Fraction(o.num, o.den) for o in h.owners}


def two_generations() -> Graph:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(2005, 3, 1), date(2005, 3, 1)))
    g.add_person("s", "spouse", alive_on=ALIVE, sex="F")
    g.add_marriage("x", "s")
    g.add_person("c1", "child 1", died=(date(2012, 6, 1), date(2012, 6, 1)))
    g.add_person("c2", "child 2", alive_on=ALIVE)
    g.add_child("c1", "x")
    g.add_child("c2", "x")
    for i in (1, 2):
        g.add_person(f"g{i}", f"grandchild {i}", alive_on=ALIVE)
        g.add_child(f"g{i}", "c1")
    g.add_holding("x", "t", "the tract", 1, 1)
    assert isinstance(g.settle("x"), Settlement)
    assert isinstance(g.settle("c1"), Settlement)
    return g


def test_before_the_first_death_the_original_holder_owns_it_all() -> None:
    assert owned(two_generations().holdings("t", date(2004, 1, 1))) == {"x": Fraction(1)}


def test_after_the_first_death_the_spouse_and_children_own_it() -> None:
    assert owned(two_generations().holdings("t", date(2006, 1, 1))) == {
        "s": Fraction(1, 3),
        "c1": Fraction(1, 3),
        "c2": Fraction(1, 3),
    }


def test_after_the_second_death_the_grandchildren_split_their_parents_third() -> None:
    h = two_generations().holdings("t", date(2013, 1, 1))
    assert owned(h) == {
        "s": Fraction(1, 3),
        "c2": Fraction(1, 3),
        "g1": Fraction(1, 6),
        "g2": Fraction(1, 6),
    }
    assert h.total == 1
    assert h.unclear == ()


def test_a_date_inside_a_death_date_range_is_flagged_unclear() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(2005, 1, 1), date(2005, 12, 31)))
    g.add_person("c1", "child 1", alive_on=ALIVE)
    g.add_child("c1", "x")
    g.add_holding("x", "t", "the tract", 1, 1)
    assert isinstance(g.settle("x"), Settlement)
    assert g.holdings("t", date(2005, 6, 1)).unclear == ("decedent",)
    assert owned(g.holdings("t", date(2006, 1, 1))) == {"c1": Fraction(1)}


def test_owner_paths_refuses_a_date_inside_a_settled_death_range() -> None:
    with closing(Graph.new()) as g:
        g.add_person("parent", "Parent", died=(date(2010, 1, 1), date(2010, 12, 31)))
        g.add_person("child", "Child", alive_on=ALIVE)
        g.add_child("child", "parent")
        g.add_holding("parent", "t", "the tract", 1, 1)
        assert isinstance(g.settle("parent"), Settlement)
        day = date(2010, 6, 1)
        assert g.holdings("t", day).unclear == ("Parent",)
        with pytest.raises(Refused) as caught:
            g.owner_paths("t", day)
        assert caught.value.code == "as_of_unclear"
        assert caught.value.message == (
            "Parent died in a date range that includes 2010-06-01, so it is not known"
            " whether the share had passed on that date"
        )
        assert g.owner_paths("t", date(2010, 12, 31)) == {"child": [["Parent", "Child"]]}


def test_an_owner_who_died_without_a_settlement_is_flagged() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1975, 1, 1), date(1975, 1, 1)))
    g.add_holding("x", "t", "the tract", 1, 1)
    h = g.holdings("t", date(1980, 1, 1))
    assert owned(h) == {"x": Fraction(1)}
    assert h.owners[0].died_unsettled


def test_reed_owner_paths_match_each_holding_on_the_court_date() -> None:
    raw = load_family(REPO_ROOT / "families" / "reed-v-norman.json")
    graph = build_graph(raw, load_rules())
    tract = "reed-premises"
    day = date(1920, 12, 31)
    try:
        export.settle_in_order(graph, raw)
        held = graph.holdings(tract, day)
        paths = graph.owner_paths(tract, day)
        jc = [
            ["J. J. Reed", "J. C. Reed"],
            ["J. J. Reed", "Rachel Norman Reed", "J. C. Reed"],
        ]
        assert paths["jc-reed"] == jc
        assert graph.owner_paths(tract, day, "jc-reed") == {"jc-reed": jc}
        assert graph.owner_paths(tract, day, "rachel-norman-reed") == {}
        assert {owner: len(lines) for owner, lines in paths.items()} == {
            h.owner: h.paths for h in held.owners
        }
        for h in held.owners:
            if h.owner != "jc-reed":
                assert paths[h.owner] == [["J. J. Reed", "Rachel Norman Reed", h.name]]
        assert graph.owner_paths(tract, date(1919, 12, 31)) == {
            "jc-reed": [jc[0]],
            "rachel-norman-reed": [["J. J. Reed", "Rachel Norman Reed"]],
        }
        assert graph.owner_paths(tract, date(1897, 12, 31)) == {"jj-reed": [["J. J. Reed"]]}
    finally:
        graph.close()


def test_relate_works_out_j_c_reeds_five_eighths_from_two_lines() -> None:
    """The README's top lines: the Georgia rule gives each death's split (1/2 to J. C. Reed from
    J. J. Reed, 1/4 from Rachel Norman Reed's half), and holdings.cypher, run by Relate,
    multiplies along each PASSED_TO line and adds the lines: 1/2 + 1/8 = 5/8."""
    statement = (REPO_ROOT / "cypher" / "holdings.cypher").read_text(encoding="utf-8")
    assert "MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)" in statement
    assert "(z[0] / g1) * (e.num / g2)" in statement
    raw = load_family(REPO_ROOT / "families" / "reed-v-norman.json")
    graph = build_graph(raw, load_rules())
    try:
        export.settle_in_order(graph, raw)
        held = {h.owner: h for h in graph.holdings("reed-premises", date(1920, 12, 31)).owners}
        assert (Fraction(held["jc-reed"].num, held["jc-reed"].den), held["jc-reed"].paths) == (
            Fraction(5, 8),
            2,
        )
    finally:
        graph.close()
