"""Statute arithmetic and refusals for one death at a time.

The people here are role names ("spouse", "child 1") in small families built to exercise one
rule each. They are test fixtures for the arithmetic, never shown as a real family. Real
families come only from court opinions, under families/.

Expected shares come from O.C.G.A. 53-2-1 (release 85) as quoted in rules/georgia.json:
the spouse shares equally with the children, never less than one-third, and the descendants of
a deceased child take that child's share per stirpes.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

import pytest

from everyheir.cypher import query
from everyheir.engine import (
    CHAIN_BOUND,
    DESCENDANTS,
    DateRange,
    Graph,
    PlannedShare,
    Refusal,
    Refused,
    Settlement,
    sums_to_one,
    wire_int,
)
from everyheir.rules import RuleBook, load_rules

DIED = (date(2010, 5, 1), date(2010, 5, 1))
BEFORE = (date(2001, 3, 1), date(2001, 3, 1))
ALIVE_LATER = date(2015, 1, 1)


def shares(result: Settlement | Refusal) -> dict[str, Fraction]:
    assert isinstance(result, Settlement), result
    return {s.heir: Fraction(s.num, s.den) for s in result.shares}


def codes(result: Settlement | Refusal) -> set[str]:
    assert isinstance(result, Refusal), result
    return {r.code for r in result.reasons}


def family(spouse: bool, children: int) -> Graph:
    g = Graph.new()
    g.add_person("x", "decedent", died=DIED, sex="M")
    if spouse:
        g.add_person("s", "spouse", alive_on=ALIVE_LATER, sex="F")
        g.add_marriage("x", "s")
    for i in range(1, children + 1):
        g.add_person(f"c{i}", f"child {i}", alive_on=ALIVE_LATER)
        g.add_child(f"c{i}", "x")
    return g


def test_spouse_and_four_children_spouse_gets_the_one_third_floor() -> None:
    result = family(spouse=True, children=4).settle("x")
    assert shares(result) == {
        "s": Fraction(1, 3),
        "c1": Fraction(1, 6),
        "c2": Fraction(1, 6),
        "c3": Fraction(1, 6),
        "c4": Fraction(1, 6),
    }


def test_spouse_and_one_child_share_equally() -> None:
    assert shares(family(spouse=True, children=1).settle("x")) == {
        "s": Fraction(1, 2),
        "c1": Fraction(1, 2),
    }


def test_spouse_and_two_children_take_one_third_each() -> None:
    assert set(shares(family(spouse=True, children=2).settle("x")).values()) == {Fraction(1, 3)}


def test_children_alone_share_equally() -> None:
    assert shares(family(spouse=False, children=3).settle("x")) == {
        "c1": Fraction(1, 3),
        "c2": Fraction(1, 3),
        "c3": Fraction(1, 3),
    }


def test_spouse_alone_is_the_sole_heir() -> None:
    assert shares(family(spouse=True, children=0).settle("x")) == {"s": Fraction(1)}


def test_every_share_names_its_statute_line() -> None:
    result = family(spouse=True, children=2).settle("x")
    assert isinstance(result, Settlement)
    assert result.era_id == "ga-ocga-53-2-1"
    lines = {s.heir: s.quote_id for s in result.shares}
    assert lines == {
        "s": "spouse-and-descendants",
        "c1": "children-first-degree",
        "c2": "children-first-degree",
    }
    assert all(s.quote_text and s.source_url for s in result.shares)


def test_grandchildren_of_a_predeceased_child_take_its_share_per_stirpes() -> None:
    g = family(spouse=True, children=1)
    g.add_person("c2", "child 2", died=BEFORE)
    g.add_child("c2", "x")
    for i in (1, 2, 3):
        g.add_person(f"g{i}", f"grandchild {i}", alive_on=ALIVE_LATER)
        g.add_child(f"g{i}", "c2")
    assert shares(g.settle("x")) == {
        "s": Fraction(1, 3),
        "c1": Fraction(1, 3),
        "g1": Fraction(1, 9),
        "g2": Fraction(1, 9),
        "g3": Fraction(1, 9),
    }


def test_per_stirpes_reaches_down_through_two_predeceased_generations() -> None:
    g = family(spouse=False, children=1)
    g.add_person("c2", "child 2", died=BEFORE)
    g.add_child("c2", "x")
    g.add_person("g1", "grandchild 1", alive_on=ALIVE_LATER)
    g.add_child("g1", "c2")
    g.add_person("g2", "grandchild 2", died=BEFORE)
    g.add_child("g2", "c2")
    for i in (1, 2):
        g.add_person(f"gg{i}", f"great-grandchild {i}", alive_on=ALIVE_LATER)
        g.add_child(f"gg{i}", "g2")
    assert shares(g.settle("x")) == {
        "c1": Fraction(1, 2),
        "g1": Fraction(1, 4),
        "gg1": Fraction(1, 8),
        "gg2": Fraction(1, 8),
    }


def test_a_predeceased_child_with_no_surviving_descendant_drops_out() -> None:
    g = family(spouse=False, children=2)
    g.add_person("c3", "child 3", died=BEFORE)
    g.add_child("c3", "x")
    assert shares(g.settle("x")) == {"c1": Fraction(1, 2), "c2": Fraction(1, 2)}


def test_settling_writes_passed_to_edges_that_sum_to_one() -> None:
    g = family(spouse=True, children=4)
    g.settle("x")
    rows = g.query(
        "MATCH (:Person {id: 'x'})-[e:PASSED_TO]->(h:Person)"
        " RETURN h.id AS h, e.num AS n, e.den AS d"
    )
    assert sum(Fraction(r["n"], r["d"]) for r in rows) == 1
    assert len(rows) == 5


# Refusals. Each one leaves the graph exactly as it was.


def test_death_in_an_unverified_era_is_refused() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1862, 2, 1), date(1862, 2, 1)))
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    assert codes(g.settle("x")) == {"unverified_era"}


def book_without_check(era_id: str = "ga-1969-widow-takes") -> RuleBook:
    """The rule book with one era's person check taken away, for tests of the release gate."""
    book = load_rules()
    eras = tuple(
        replace(e, person_checked=False, person_problems=("no person check, for this test",))
        if e.id == era_id
        else e
        for e in book.eras
    )
    return replace(book, eras=eras)


def test_death_in_a_verified_era_no_person_has_checked_is_refused_on_release() -> None:
    g = Graph.new(book=book_without_check())
    g.add_person("x", "decedent", died=(date(1975, 2, 1), date(1975, 2, 1)))
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    result = g.settle("x")
    assert codes(result) == {"not_person_checked"}
    assert isinstance(result, Refusal)
    assert result.reasons[0].message == (
        "rule era ga-1969-widow-takes has no recorded check that still counts:"
        " no person check, for this test"
    )


def test_death_in_the_disputed_1968_window_is_refused_by_name() -> None:
    g = Graph.new(development=True)
    g.add_person("x", "decedent", died=(date(1968, 9, 1), date(1968, 9, 1)))
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    assert codes(g.settle("x")) == {"rule_date_disputed"}


def test_death_date_range_across_two_eras_is_refused() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1997, 6, 1), date(1998, 6, 1)))
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    assert codes(g.settle("x")) == {"era_span"}


def test_death_after_the_last_checked_code_release_is_refused() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(2027, 1, 5), date(2027, 1, 5)))
    g.add_person("c1", "child 1", alive_on=date(2028, 1, 1))
    g.add_child("c1", "x")
    assert codes(g.settle("x")) == {"no_era"}


def test_no_death_date_is_refused() -> None:
    g = Graph.new()
    g.add_person("x", "decedent")
    assert codes(g.settle("x")) == {"no_death_date"}


def test_an_heir_with_no_death_date_and_no_proof_of_life_is_refused() -> None:
    g = family(spouse=False, children=1)
    g.add_person("c2", "child 2")
    g.add_child("c2", "x")
    assert codes(g.settle("x")) == {"survivorship_unclear"}


def test_an_heir_who_died_the_same_day_is_refused() -> None:
    g = family(spouse=False, children=1)
    g.add_person("c2", "child 2", died=DIED)
    g.add_child("c2", "x")
    assert codes(g.settle("x")) == {"survivorship_unclear"}


def test_an_heir_who_died_two_days_later_survived_the_decedent() -> None:
    """Georgia has no 120-hour survival rule between two deaths (that clause in 53-2-1 is a
    posthumous child surviving birth). A death on a later day than the decedent's is survival."""
    g = family(spouse=False, children=1)
    g.add_person("c2", "child 2", died=(date(2010, 5, 3), date(2010, 5, 3)))
    g.add_child("c2", "x")
    assert shares(g.settle("x")) == {"c1": Fraction(1, 2), "c2": Fraction(1, 2)}


def test_a_proof_of_life_narrows_a_broad_death_range() -> None:
    """Died some time in 2010, but alive on June 1: so after the May 1 death."""
    g = family(spouse=False, children=1)
    g.add_person(
        "c2", "child 2", died=(date(2010, 1, 1), date(2010, 12, 31)), alive_on=date(2010, 6, 1)
    )
    g.add_child("c2", "x")
    assert shares(g.settle("x")) == {"c1": Fraction(1, 2), "c2": Fraction(1, 2)}


def test_alive_on_the_same_day_as_the_death_does_not_show_survival() -> None:
    g = family(spouse=False, children=1)
    g.add_person("c2", "child 2", alive_on=date(2010, 5, 1))
    g.add_child("c2", "x")
    assert codes(g.settle("x")) == {"survivorship_unclear"}


def test_an_heir_whose_death_range_overlaps_the_decedents_is_refused() -> None:
    g = family(spouse=False, children=1)
    g.add_person("c2", "child 2", died=(date(2010, 1, 1), date(2010, 12, 31)))
    g.add_child("c2", "x")
    assert codes(g.settle("x")) == {"survivorship_unclear"}


def test_a_child_born_within_ten_months_and_alive_after_settles_as_a_child() -> None:
    """O.C.G.A. 53-2-1(b)(1): born after the death, within ten months of it and alive 120 hours
    or more after birth, so a child in being at the death; conception is taken as entered."""
    g = family(spouse=True, children=1)
    g.add_person("c2", "child 2", born=(date(2010, 9, 1), date(2010, 9, 1)), alive_on=ALIVE_LATER)
    g.add_child("c2", "x")
    result = g.settle("x")
    assert shares(result) == {"s": Fraction(1, 3), "c1": Fraction(1, 3), "c2": Fraction(1, 3)}
    assert isinstance(result, Settlement)
    assert any(
        a.startswith("child 2 was born after decedent died. The record shows the birth before")
        and "conception before the death is assumed, which a family has no field to record. So"
        " under O.C.G.A. 53-2-1(b)(1) child 2 is treated as a child in being at the death"
        in a
        for a in result.assumptions
    )


@pytest.mark.parametrize(
    ("died", "settles"), [(date(2010, 3, 19), False), (date(2010, 3, 20), True)]
)
def test_120_hours_hold_whatever_the_hours_and_any_clock_change(died: date, settles: bool) -> None:
    """Born on March 13, 2010 and dead on March 19: 23:59 to 00:01 is under 120 hours, because
    Georgia's clocks moved forward on March 14. Seven days apart always holds 120 hours."""
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(2010, 1, 1), date(2010, 1, 1)), sex="M")
    g.add_person("s", "spouse", alive_on=ALIVE_LATER, sex="F")
    g.add_marriage("x", "s")
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    g.add_person("c2", "child 2", born=(date(2010, 3, 13), date(2010, 3, 13)), died=(died, died))
    g.add_child("c2", "x")
    result = g.settle("x")
    assert isinstance(result, Settlement) == settles, result


@pytest.mark.parametrize(
    ("born", "alive_on", "died"),
    [
        # Eleven months after the death.
        ((date(2011, 4, 1), date(2011, 4, 1)), ALIVE_LATER, None),
        # Within ten months, but died three days after birth.
        ((date(2010, 9, 1), date(2010, 9, 1)), None, (date(2010, 9, 4), date(2010, 9, 4))),
        # Within ten months, with nothing to show it lived 120 hours.
        ((date(2010, 9, 1), date(2010, 9, 1)), None, None),
    ],
    ids=["eleven-months", "died-after-three-days", "life-not-shown"],
)
def test_a_child_born_after_the_death_outside_the_quoted_terms_is_refused(
    born: tuple[date, date], alive_on: date | None, died: tuple[date, date] | None
) -> None:
    g = family(spouse=True, children=1)
    g.add_person("c2", "child 2", born=born, alive_on=alive_on, died=died)
    g.add_child("c2", "x")
    result = g.settle("x")
    assert codes(result) == {"posthumous_child"}
    assert isinstance(result, Refusal)
    assert result.reasons[0].message == (
        "child 2 was born after decedent died, and the record does not show the birth before"
        " the ten-month anniversary of the death and a day child 2 was alive at least seven days"
        " after the birth, the engine's test for 120 hours of life"
    )


def test_a_posthumous_child_is_refused_where_no_after_born_rule_is_quoted() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1990, 5, 1), date(1990, 5, 1)), sex="M")
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    g.add_person("c2", "child 2", born=(date(1990, 9, 1), date(1990, 9, 1)), alive_on=ALIVE_LATER)
    g.add_child("c2", "x")
    result = g.settle("x")
    assert codes(result) == {"posthumous_child"}
    assert isinstance(result, Refusal)
    assert result.reasons[0].message == "child 2 was born after decedent died; not modeled"


def test_a_birth_range_overlapping_the_death_is_refused() -> None:
    g = family(spouse=False, children=1)
    g.add_person("c2", "child 2", born=(date(2010, 1, 1), date(2010, 12, 31)), alive_on=ALIVE_LATER)
    g.add_child("c2", "x")
    assert codes(g.settle("x")) == {"birth_unclear"}


def test_two_surviving_spouses_are_refused() -> None:
    g = family(spouse=True, children=1)
    g.add_person("s2", "second spouse", alive_on=ALIVE_LATER, sex="F")
    g.add_marriage("x", "s2")
    assert codes(g.settle("x")) == {"two_spouses"}


def test_no_spouse_and_no_descendant_is_refused_as_out_of_scope() -> None:
    """Before 1998 no era quotes the nearest-degree rule, so other relatives aren't covered."""
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1990, 5, 1), date(1990, 5, 1)))
    result = g.settle("x")
    assert codes(result) == {"no_heirs_in_scope"}
    assert isinstance(result, Refusal)
    assert result.reasons[0].message == (
        "no spouse or descendant survived decedent; other relatives are not covered"
    )


def test_no_relative_at_all_is_refused_under_the_nearest_degree_rule() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=DIED)
    result = g.settle("x")
    assert codes(result) == {"no_heirs_in_scope"}
    assert isinstance(result, Refusal)
    assert result.reasons[0].message == (
        "no spouse, descendant or other relative in the record survived decedent"
    )


def test_no_spouse_and_every_child_predeceased_is_refused() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=DIED)
    g.add_person("c1", "child 1", died=BEFORE)
    g.add_child("c1", "x")
    g.add_person("g1", "grandchild 1", alive_on=ALIVE_LATER)
    g.add_child("g1", "c1")
    assert codes(g.settle("x")) == {"all_children_predeceased"}


def test_a_descendant_through_two_lines_is_refused() -> None:
    g = family(spouse=False, children=2)
    g.add_person("c3", "child 3", died=BEFORE)
    g.add_child("c3", "x")
    g.add_person("c4", "child 4", died=BEFORE)
    g.add_child("c4", "x")
    g.add_person("g2", "grandchild 2", alive_on=ALIVE_LATER)
    g.add_child("g2", "c3")
    g.add_child("g2", "c4")
    assert codes(g.settle("x")) == {"two_lines_of_descent"}


def test_settling_twice_is_refused() -> None:
    g = family(spouse=True, children=1)
    assert isinstance(g.settle("x"), Settlement)
    assert codes(g.settle("x")) == {"already_settled"}


def test_a_death_in_the_checked_1969_era_settles_on_release() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1975, 2, 1), date(1975, 2, 1)))
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    assert shares(g.settle("x")) == {"c1": Fraction(1)}


def test_a_refusal_writes_nothing() -> None:
    g = Graph.new(book=book_without_check())
    g.add_person("x", "decedent", died=(date(1975, 2, 1), date(1975, 2, 1)))
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    before = g.query("MATCH ()-[e]->() RETURN count(e) AS n")[0]["n"]
    assert isinstance(g.settle("x"), Refusal)
    assert g.query("MATCH ()-[e]->() RETURN count(e) AS n")[0]["n"] == before


def test_shares_that_do_not_sum_to_one_roll_back(monkeypatch: pytest.MonkeyPatch) -> None:
    import everyheir.engine as engine

    real = engine.plan_shares

    def broken(*args: object, **kwargs: object) -> object:
        plan = real(*args, **kwargs)  # type: ignore[arg-type]
        return plan[:-1]

    monkeypatch.setattr(engine, "plan_shares", broken)
    g = family(spouse=True, children=2)
    assert codes(g.settle("x")) == {"shares_do_not_sum"}
    assert g.query("MATCH ()-[e:PASSED_TO]->() RETURN count(e) AS n")[0]["n"] == 0
    assert g.query("MATCH ()-[e:SETTLED_UNDER]->() RETURN count(e) AS n")[0]["n"] == 0


# Guards when a family is entered.


def test_a_person_cannot_be_their_own_ancestor() -> None:
    g = family(spouse=False, children=1)
    g.add_person("g1", "grandchild 1", alive_on=ALIVE_LATER)
    g.add_child("g1", "c1")
    before = snapshot(g, FACT_NODES), snapshot(g, FACT_EDGES)
    with pytest.raises(Refused) as caught:
        g.add_child("x", "g1")
    assert caught.value.code == "cycle"
    assert (snapshot(g, FACT_NODES), snapshot(g, FACT_EDGES)) == before
    assert caught.value.message == (
        "'x' would become their own ancestor: 'g1' is a child of 'c1', and 'c1' is a child of 'x'"
    )


@pytest.mark.parametrize(("a", "b"), [("x", "g1"), ("g1", "x")])
def test_marriage_to_a_grandparent_names_the_same_line(a: str, b: str) -> None:
    g = family(spouse=False, children=1)
    g.add_person("g1", "grandchild 1", alive_on=ALIVE_LATER)
    g.add_child("g1", "c1")
    before = snapshot(g, FACT_NODES), snapshot(g, FACT_EDGES)
    with pytest.raises(Refused) as caught:
        g.add_marriage(a, b)
    assert caught.value.code == "married_in_line"
    assert (snapshot(g, FACT_NODES), snapshot(g, FACT_EDGES)) == before
    assert caught.value.message == (
        f"{a!r} and {b!r} are in one line of descent: "
        "'g1' is a child of 'c1', and 'c1' is a child of 'x'"
    )


def test_parent_link_names_both_spouses_and_marks_the_proposed_step() -> None:
    g = Graph.new()
    for person in ("a", "b", "c", "d"):
        g.add_person(person, person)
    g.add_child("d", "c")
    g.add_child("b", "a")
    g.add_marriage("d", "a")
    before = snapshot(g, FACT_NODES), snapshot(g, FACT_EDGES)
    with pytest.raises(Refused) as caught:
        g.add_child("c", "b")
    assert caught.value.code == "married_in_line"
    assert (snapshot(g, FACT_NODES), snapshot(g, FACT_EDGES)) == before
    assert caught.value.message == (
        "linking 'c' to 'b' would put a married couple in one line: "
        "'d' is a child of 'c', and 'c' would be a child of 'b', and 'b' is a child of 'a'"
    )


@pytest.mark.parametrize(
    ("links", "marriage", "child", "parent", "line"),
    [
        # The spouse is the proposed child, and the other spouse the proposed parent.
        ([], ("a", "b"), "a", "b", "'a' would be a child of 'b'"),
        # The spouse is the proposed child, and the other spouse an ancestor of the parent.
        (
            [("b", "a")],
            ("c", "a"),
            "c",
            "b",
            "'c' would be a child of 'b', and 'b' is a child of 'a'",
        ),
    ],
)
def test_a_spouse_at_either_end_of_the_proposed_link_is_named(
    links: list[tuple[str, str]], marriage: tuple[str, str], child: str, parent: str, line: str
) -> None:
    g = Graph.new()
    for person in ("a", "b", "c"):
        g.add_person(person, person)
    for c, p in links:
        g.add_child(c, p)
    g.add_marriage(*marriage)
    before = snapshot(g, FACT_NODES), snapshot(g, FACT_EDGES)
    with pytest.raises(Refused) as caught:
        g.add_child(child, parent)
    assert caught.value.code == "married_in_line"
    assert (snapshot(g, FACT_NODES), snapshot(g, FACT_EDGES)) == before
    assert caught.value.message == (
        f"linking {child!r} to {parent!r} would put a married couple in one line: {line}"
    )


def test_a_child_born_before_a_parent_is_refused() -> None:
    g = Graph.new()
    g.add_person("p", "parent", born=(date(1950, 1, 1), date(1950, 1, 1)))
    g.add_person("c", "child", born=(date(1940, 1, 1), date(1940, 1, 1)))
    with pytest.raises(Refused) as caught:
        g.add_child("c", "p")
    assert caught.value.code == "child_born_before_parent"


def test_a_duplicate_person_id_is_refused() -> None:
    """Regression: setting the graph type after a uniqueness constraint drops the constraint."""
    g = Graph.new()
    g.add_person("x", "decedent")
    with pytest.raises(Refused) as caught:
        g.add_person("x", "someone else")
    assert caught.value.code == "duplicate_person"


def test_a_death_range_written_backwards_is_refused() -> None:
    g = Graph.new()
    with pytest.raises(Refused) as caught:
        g.add_person("x", "decedent", died=(date(2010, 5, 2), date(2010, 5, 1)))
    assert caught.value.code == "bad_date_range"


@pytest.mark.parametrize(
    ("parts", "whole"),
    [
        ((Fraction(1, 2), Fraction(1, 2)), True),
        ((Fraction(1, 2),), False),
        ((Fraction(2, 3), Fraction(1, 2)), False),
    ],
)
def test_a_plan_counts_as_whole_only_at_exactly_one(
    parts: tuple[Fraction, ...], whole: bool
) -> None:
    plan = [PlannedShare(f"h{i}", part, DESCENDANTS) for i, part in enumerate(parts)]
    assert sums_to_one(plan) is whole


def test_a_bad_sum_found_after_the_write_rolls_the_write_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Cypher re-sum after the write is the last check. It must undo the write."""
    import everyheir.engine as engine

    real = engine.plan_shares

    def broken(*args: object, **kwargs: object) -> object:
        plan = real(*args, **kwargs)  # type: ignore[arg-type]
        return plan[:-1]

    monkeypatch.setattr(engine, "plan_shares", broken)
    monkeypatch.setattr(engine, "sums_to_one", lambda plan: True)
    g = family(spouse=True, children=2)
    assert codes(g.settle("x")) == {"shares_do_not_sum"}
    assert g.query("MATCH ()-[e:PASSED_TO]->() RETURN count(e) AS n")[0]["n"] == 0
    assert g.query("MATCH ()-[e:SETTLED_UNDER]->() RETURN count(e) AS n")[0]["n"] == 0


def test_a_spouse_who_died_two_days_later_survived_the_decedent() -> None:
    g = family(spouse=False, children=1)
    g.add_person("s", "spouse", died=(date(2010, 5, 3), date(2010, 5, 3)), sex="F")
    g.add_marriage("x", "s")
    assert shares(g.settle("x")) == {"s": Fraction(1, 2), "c1": Fraction(1, 2)}


def test_a_spouse_whose_broad_death_range_is_narrowed_by_proof_of_life_survived() -> None:
    g = family(spouse=False, children=1)
    g.add_person(
        "s", "spouse", died=(date(2010, 1, 1), date(2010, 12, 31)), alive_on=date(2010, 6, 1)
    )
    g.add_marriage("x", "s")
    assert shares(g.settle("x")) == {"s": Fraction(1, 2), "c1": Fraction(1, 2)}


def test_a_spouse_who_died_the_same_day_is_refused() -> None:
    g = family(spouse=False, children=1)
    g.add_person("s", "spouse", died=DIED, sex="F")
    g.add_marriage("x", "s")
    assert codes(g.settle("x")) == {"survivorship_unclear"}


def test_descendants_of_a_surviving_child_do_not_matter() -> None:
    """A surviving child takes the whole line, so their own children's records are not read."""
    g = family(spouse=False, children=2)
    g.add_person("g1", "grandchild with no dates")
    g.add_child("g1", "c1")
    g.add_person("g2", "grandchild born later", born=(date(2012, 1, 1), date(2012, 1, 1)))
    g.add_child("g2", "c1")
    assert shares(g.settle("x")) == {"c1": Fraction(1, 2), "c2": Fraction(1, 2)}


def unchecked_book() -> RuleBook:
    book = load_rules()
    eras = tuple(replace(e, person_checked=False) for e in book.eras)
    return replace(book, eras=eras)


def test_the_release_path_refuses_an_era_no_person_has_checked() -> None:
    g = Graph.new(book=unchecked_book())
    g.add_person("x", "decedent", died=DIED)
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    assert codes(g.settle("x")) == {"not_person_checked"}


def test_development_runs_an_unchecked_era_and_says_so() -> None:
    g = Graph.new(book=unchecked_book(), development=True)
    g.add_person("x", "decedent", died=DIED)
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    result = g.settle("x")
    assert isinstance(result, Settlement)
    assert result.person_checked is False


def test_a_release_settlement_under_a_checked_era_says_so() -> None:
    result = family(spouse=True, children=1).settle("x")
    assert isinstance(result, Settlement)
    assert result.person_checked is True


@pytest.mark.parametrize("entry", ["person", "child", "marriage", "holding"])
def test_no_fact_can_be_entered_after_a_death_is_settled(entry: str) -> None:
    """A late-found heir must not leave the old shares standing: once a death is settled the
    facts are frozen, and an edit means a new graph and a full replay."""
    g = family(spouse=False, children=1)
    g.add_holding("x", "home", "home place", 1, 1)
    g.add_person("d1", "a later-found child", alive_on=ALIVE_LATER)
    assert isinstance(g.settle("x"), Settlement)
    late: dict[str, Callable[[], None]] = {
        "person": lambda: g.add_person("late", "another child", alive_on=ALIVE_LATER),
        "child": lambda: g.add_child("d1", "x"),
        "marriage": lambda: g.add_marriage("c1", "d1"),
        "holding": lambda: g.add_holding("d1", "other", "other tract", 1, 1),
    }
    with pytest.raises(Refused) as caught:
        late[entry]()
    assert caught.value.code == "facts_frozen"
    assert {h.owner for h in g.holdings("home", ALIVE_LATER).owners} == {"c1"}


def test_a_share_outside_zero_and_one_is_refused_never_written() -> None:
    """A spouse floor above 1 would hand the spouse 4/3 and the child -1/3, and the two still
    add up to exactly 1. Every share must be above 0 and at most 1."""
    book = load_rules()
    current = book.era("ga-ocga-53-2-1")
    assert current.spouse is not None
    bad = replace(current, spouse=replace(current.spouse, floor_num=4, floor_den=3))
    eras = tuple(bad if e.id == current.id else e for e in book.eras)
    g = Graph.new(book=replace(book, eras=eras))
    g.add_person("x", "decedent", died=DIED, sex="M")
    g.add_person("s", "spouse", alive_on=ALIVE_LATER, sex="F")
    g.add_marriage("x", "s")
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    g.add_holding("x", "home", "home place", 1, 1)
    assert codes(g.settle("x")) == {"share_out_of_bounds"}
    assert {h.owner for h in g.holdings("home", ALIVE_LATER).owners} == {"x"}


def test_a_holding_entered_twice_is_refused_by_the_graph() -> None:
    g = family(spouse=False, children=1)
    g.add_holding("x", "home", "home place", 1, 2)
    with pytest.raises(Refused) as caught:
        g.add_holding("x", "home", "home place", 1, 2)
    assert caught.value.code == "duplicate_holding"


def test_a_tract_cannot_be_held_more_than_once_over() -> None:
    g = family(spouse=False, children=1)
    g.add_holding("x", "home", "home place", 2, 3)
    with pytest.raises(Refused) as caught:
        g.add_holding("c1", "home", "home place", 1, 2)
    assert caught.value.code == "tract_over_one"
    g.add_holding("c1", "home", "home place", 1, 3)


def stored(g: Graph) -> list[str]:
    """Every node and relationship the graph holds."""
    rows = g.query(query("store_nodes")) + g.query(query("store_relationships"))
    return sorted(repr(sorted(row.items())) for row in rows)


@pytest.mark.parametrize(("num", "den"), [(1, 2**63), (2**63, 2**63), (2**64, 2**64 + 1)])
def test_a_holding_relate_cannot_hold_is_refused_and_leaves_the_graph(num: int, den: int) -> None:
    """A numerator or denominator past 2**63 - 1 raised Relate's OverflowError."""
    g = family(spouse=False, children=1)
    before = stored(g)
    with pytest.raises(Refused) as caught:
        g.add_holding("x", "home", "home place", num, den)
    assert caught.value.code == "bad_value"
    assert stored(g) == before
    largest = 2**63 - 1
    g.add_holding("x", "home", "home place", largest, largest)


def test_a_holding_for_a_person_never_entered_is_refused_and_leaves_the_graph() -> None:
    """add_holding.cypher MERGEs the tract, then its MATCH on the person finds nobody: the store
    gained a tract with no holder and the call returned as if it had worked."""
    g = family(spouse=False, children=1)
    before = stored(g)
    with pytest.raises(Refused) as caught:
        g.add_holding("nobody", "far", "the far field", 1, 2)
    assert caught.value.code == "unknown_person"
    assert stored(g) == before


SAME_DAY_1975 = (date(1975, 3, 1), date(1975, 3, 1))


def simultaneous_family(
    development: bool, died: DateRange = DIED, book: RuleBook | None = None
) -> Graph:
    """x and child c2 die together with no evidence of order; c2 leaves g; c1 survives."""
    g = Graph.new(book=book, development=development)
    g.add_person("x", "decedent", died=died, sex="M")
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    g.add_person("c2", "child 2", died=died)
    g.add_child("c2", "x")
    g.add_person("g", "grandchild through child 2", alive_on=ALIVE_LATER)
    g.add_child("g", "c2")
    g.add_simultaneous_death("x", "c2")
    return g


def test_a_simultaneous_death_from_1998_treats_the_other_as_dying_first() -> None:
    """53-10-2: x's property passes as if x survived c2, so c2's line takes by representation."""
    result = simultaneous_family(development=True).settle("x")
    assert shares(result) == {"c1": Fraction(1, 2), "g": Fraction(1, 2)}
    assert isinstance(result, Settlement)
    assert any(
        "53-10-2" in a and "as if that individual had survived" in a for a in result.assumptions
    )


def test_a_simultaneous_death_rule_no_person_has_checked_is_refused_on_release() -> None:
    book = load_rules()
    unchecked = tuple(replace(r, person_checked=False) for r in book.survivorship)
    g = simultaneous_family(development=False, book=replace(book, survivorship=unchecked))
    result = g.settle("x")
    assert codes(result) == {"not_person_checked"}
    assert isinstance(result, Refusal)
    assert result.reasons[0].message == (
        "rule ga-ocga-53-10-2 has no recorded check that still counts: no recorded check"
    )


def test_a_simultaneous_death_from_1998_settles_on_release_once_checked() -> None:
    result = simultaneous_family(development=False).settle("x")
    assert shares(result) == {"c1": Fraction(1, 2), "g": Fraction(1, 2)}
    assert isinstance(result, Settlement) and result.person_checked


def test_a_simultaneous_death_before_1998_is_refused_by_name() -> None:
    result = simultaneous_family(development=True, died=SAME_DAY_1975).settle("x")
    assert codes(result) == {"simultaneous_death_rule_unread"}


def test_a_simultaneous_spouse_takes_nothing_from_1998() -> None:
    g = Graph.new(development=True)
    g.add_person("x", "decedent", died=DIED, sex="M")
    g.add_person("s", "spouse", died=DIED, sex="F")
    g.add_marriage("x", "s")
    g.add_person("c1", "child 1", alive_on=ALIVE_LATER)
    g.add_child("c1", "x")
    g.add_simultaneous_death("s", "x")
    assert shares(g.settle("x")) == {"c1": Fraction(1)}


def test_a_simultaneous_death_needs_dates_that_show_no_order() -> None:
    g = family(spouse=False, children=1)
    g.add_person("c2", "child 2", died=(date(2010, 5, 3), date(2010, 5, 3)))
    g.add_child("c2", "x")
    with pytest.raises(Refused) as caught:
        g.add_simultaneous_death("x", "c2")
    assert caught.value.code == "deaths_ordered"


def passing_chain(people: int) -> Graph:
    """g0 holds the home place and dies leaving their spouse g1; from then on each g(i) dies
    leaving one child, g(i+1), who survives them. The first step is a marriage so the share
    can pass through 31 deaths while no one sits more than 30 generations below anyone."""
    g = Graph.new(development=True)
    for i in range(people):
        day = date(2000, 1, 1) + timedelta(days=10 * i)
        if i < people - 1:
            g.add_person(f"g{i}", f"generation {i}", died=(day, day))
        else:
            g.add_person(f"g{i}", f"generation {i}", alive_on=date(2020, 1, 1))
        if i == 1:
            g.add_marriage("g0", "g1")
        elif i:
            g.add_child(f"g{i}", f"g{i - 1}")
    g.add_holding("g0", "home", "home place", 1, 1)
    return g


def test_a_share_passes_through_thirty_deaths_in_a_row() -> None:
    g = passing_chain(31)
    for i in range(30):
        assert isinstance(g.settle(f"g{i}"), Settlement), i
    held = g.holdings("home", date(2020, 1, 1))
    assert [(h.owner, h.num, h.den) for h in held.owners] == [("g30", 1, 1)]


def test_a_thirty_first_death_in_a_row_is_refused_by_name() -> None:
    g = passing_chain(32)
    for i in range(30):
        assert isinstance(g.settle(f"g{i}"), Settlement), i
    assert codes(g.settle("g30")) == {"chain_too_deep"}
    held = g.holdings("home", date(2020, 1, 1))
    assert [(h.owner, h.num, h.den) for h in held.owners] == [("g30", 1, 1)]


def test_settling_out_of_order_cannot_build_a_chain_past_the_bound() -> None:
    g = passing_chain(32)
    for i in range(1, 31):
        assert isinstance(g.settle(f"g{i}"), Settlement), i
    assert codes(g.settle("g0")) == {"chain_too_deep"}


def test_the_holdings_reads_and_the_settle_check_use_the_same_bound() -> None:
    root = Path(__file__).parents[1] / "cypher"
    for name in ("holdings", "holdings_unclear"):
        text = (root / f"{name}.cypher").read_text(encoding="utf-8")
        assert f"->{{0,{CHAIN_BOUND}}}" in text, name
        assert "->{0,}" not in text, name
    check = (root / "chain_over_bound.cypher").read_text(encoding="utf-8")
    assert f"->{{{CHAIN_BOUND + 1}}}" in check


@pytest.mark.parametrize("value", [1, "1.5", "", "1e3", " 1", None])
def test_a_wire_integer_must_be_a_string_of_digits(value: object) -> None:
    with pytest.raises(TypeError):
        wire_int(value)


def test_a_wire_integer_reads_past_64_bits_exactly() -> None:
    assert wire_int(str(2**70)) == 2**70
    assert wire_int("-3") == -3


FACT_NODES = "MATCH (n) RETURN labels(n) AS labels, properties(n) AS props"
FACT_EDGES = (
    "MATCH (a)-[r]->(b) WHERE NOT type(r) IN ['PASSED_TO', 'SETTLED_UNDER'] "
    "RETURN coalesce(a.id, '') AS a, type(r) AS type, properties(r) AS props, "
    "coalesce(b.id, '') AS b"
)
DERIVED = "MATCH ()-[r:PASSED_TO|SETTLED_UNDER]->() RETURN count(r) AS n"


def snapshot(g: Graph, cypher: str) -> list[str]:
    return sorted(repr(sorted(row.items())) for row in g.query(cypher))


def test_clearing_derived_edges_touches_no_fact_and_the_replay_matches() -> None:
    g = family(spouse=True, children=2)
    g.add_holding("x", "home", "home place", 1, 1)
    first = g.settle("x")
    assert isinstance(first, Settlement)
    nodes, edges = snapshot(g, FACT_NODES), snapshot(g, FACT_EDGES)
    assert g.query(DERIVED)[0]["n"] > 0
    g.query(query("clear_derived"))
    assert g.query(DERIVED)[0]["n"] == 0
    assert snapshot(g, FACT_NODES) == nodes
    assert snapshot(g, FACT_EDGES) == edges
    again = g.settle("x")
    assert isinstance(again, Settlement)
    assert shares(again) == shares(first)


def test_a_day_the_decedent_was_alive_moves_the_ten_months_later() -> None:
    """Died between January 1 and February 1, 2010, and alive on January 31: the death was on
    January 31 at the earliest, so a birth on November 1 is within ten months."""
    g = Graph.new()
    g.add_person(
        "x", "decedent", died=(date(2010, 1, 1), date(2010, 2, 1)), alive_on=date(2010, 1, 31)
    )
    g.add_person(
        "c", "child", born=(date(2010, 11, 1), date(2010, 11, 1)), alive_on=date(2010, 11, 15)
    )
    g.add_child("c", "x")
    assert shares(g.settle("x")) == {"c": Fraction(1)}


def test_a_date_past_the_last_day_a_date_can_hold_is_refused_not_a_crash() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(9999, 3, 1), date(9999, 3, 1)))
    g.add_person(
        "c", "child", born=(date(9999, 12, 25), date(9999, 12, 25)), died=(date(9999, 12, 31),) * 2
    )
    g.add_child("c", "x")
    result = g.what_if(death="x", era="ga-ocga-53-2-1")
    (scenario,) = result.scenarios
    assert scenario.refusal is not None
    assert [r.code for r in scenario.refusal.reasons] == ["posthumous_child"]
