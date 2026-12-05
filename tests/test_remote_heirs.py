"""The nearest-degree rule, O.C.G.A. 53-2-1(c)(2) and (c)(4) to (c)(8), with the half-blood rule
of (b)(2): a death in an era that quotes it, leaving no spouse and no line of descent, settles on
the parents, then the siblings (or, when none survives, the nieces and nephews), then the
grandparents, then the uncles and aunts (or the first cousins), then the relatives with the
fewest steps up to a common ancestor and down. Each share names the quote it rests on."""

from __future__ import annotations

from datetime import date
from fractions import Fraction

import pytest

from everyheir.engine import (
    FIRST_COUSINS,
    GRANDPARENTS,
    NIECES_AND_NEPHEWS,
    PARENTS,
    REMOTE_DEGREES,
    SIBLINGS,
    UNCLES_AND_AUNTS,
    Graph,
    Refusal,
    Settlement,
)

DIED = (date(2010, 5, 1), date(2010, 5, 1))
BEFORE = (date(2001, 3, 1), date(2001, 3, 1))
LATER = date(2015, 1, 1)


def graph() -> Graph:
    g = Graph.new()
    g.add_person("x", "decedent", died=DIED, sex="M")
    return g


def alive(g: Graph, id: str, *parents: str) -> None:
    g.add_person(id, id, alive_on=LATER)
    for parent in parents:
        g.add_child(id, parent)


def dead(g: Graph, id: str, *parents: str) -> None:
    g.add_person(id, id, died=BEFORE)
    for parent in parents:
        g.add_child(id, parent)


def link(g: Graph, child: str, *parents: str) -> None:
    for parent in parents:
        g.add_child(child, parent)


def settled(g: Graph) -> Settlement:
    result = g.settle("x")
    assert isinstance(result, Settlement), result
    return result


def split(result: Settlement) -> dict[str, tuple[Fraction, str]]:
    return {s.heir: (Fraction(s.num, s.den), s.quote_id) for s in result.shares}


def refused(g: Graph) -> set[str]:
    result = g.settle("x")
    assert isinstance(result, Refusal), result
    return {r.code for r in result.reasons}


def parents(
    g: Graph, mother: str = "mother", father: str = "father", alive_too: bool = False
) -> None:
    (alive if alive_too else dead)(g, mother)
    (alive if alive_too else dead)(g, father)
    link(g, "x", mother, father)


def test_surviving_parents_share_equally() -> None:
    g = graph()
    parents(g, alive_too=True)
    result = settled(g)
    assert split(result) == {
        "mother": (Fraction(1, 2), PARENTS),
        "father": (Fraction(1, 2), PARENTS),
    }
    assert (
        "mother is treated as not having lost the right to inherit from decedent by abandoning"
        " decedent as a minor child, which a family has no field to record" in result.assumptions
    )
    assert (
        "decedent is treated as a birth child of mother: not adopted out, and not born outside"
        " the marriage without proof, as entered." in result.assumptions
    )
    assert result.shares[0].quote_text.startswith(
        "Parents of the decedent are in the second degree"
    )


def test_one_surviving_parent_takes_it_all() -> None:
    g = graph()
    alive(g, "mother")
    dead(g, "father")
    link(g, "x", "mother", "father")
    assert split(settled(g)) == {"mother": (Fraction(1), PARENTS)}


def test_a_parent_the_record_cant_place_stops_the_answer() -> None:
    g = graph()
    g.add_person("mother", "mother")
    link(g, "x", "mother")
    assert refused(g) == {"survivorship_unclear"}


def test_siblings_share_and_a_dead_siblings_children_take_its_share() -> None:
    g = graph()
    parents(g)
    alive(g, "s1", "mother", "father")
    dead(g, "s2", "mother", "father")
    alive(g, "n1", "s2")
    alive(g, "n2", "s2")
    assert split(settled(g)) == {
        "s1": (Fraction(1, 2), SIBLINGS),
        "n1": (Fraction(1, 4), SIBLINGS),
        "n2": (Fraction(1, 4), SIBLINGS),
    }


def test_with_no_sibling_alive_the_nieces_and_nephews_share_equally() -> None:
    g = graph()
    parents(g)
    dead(g, "s1", "mother", "father")
    dead(g, "s2", "mother", "father")
    alive(g, "n1", "s1")
    alive(g, "n2", "s2")
    alive(g, "n3", "s2")
    third = (Fraction(1, 3), NIECES_AND_NEPHEWS)
    assert split(settled(g)) == {"n1": third, "n2": third, "n3": third}


def test_a_dead_nieces_descendants_take_her_share_per_stirpes() -> None:
    g = graph()
    parents(g)
    dead(g, "s1", "mother", "father")
    alive(g, "n1", "s1")
    dead(g, "n2", "s1")
    alive(g, "g1", "n2")
    alive(g, "g2", "n2")
    assert split(settled(g)) == {
        "n1": (Fraction(1, 2), NIECES_AND_NEPHEWS),
        "g1": (Fraction(1, 4), NIECES_AND_NEPHEWS),
        "g2": (Fraction(1, 4), NIECES_AND_NEPHEWS),
    }


def test_a_half_blood_sibling_counts_as_a_whole_blood_one_and_the_rule_is_cited() -> None:
    g = graph()
    parents(g)
    dead(g, "stepmother")
    alive(g, "full", "mother", "father")
    alive(g, "half", "father", "stepmother")
    result = settled(g)
    assert split(result) == {"full": (Fraction(1, 2), SIBLINGS), "half": (Fraction(1, 2), SIBLINGS)}
    (line,) = [a for a in result.assumptions if "half-blood" in a]
    assert line.startswith(
        "half has one parent in common with decedent in the record; under O.C.G.A. 53-2-1(b)(2)"
    )
    assert "so the share is the same either way" in line
    assert (
        '"The half-blood, whether on the maternal or paternal side, are considered equally' in line
    )


def test_grandparents_share_when_no_parent_or_sibling_line_survives() -> None:
    g = graph()
    parents(g)
    alive(g, "grandmother")
    alive(g, "grandfather")
    link(g, "father", "grandmother", "grandfather")
    half = (Fraction(1, 2), GRANDPARENTS)
    assert split(settled(g)) == {"grandmother": half, "grandfather": half}


def test_uncles_share_and_only_a_dead_uncles_children_take_his_share() -> None:
    g = graph()
    parents(g)
    dead(g, "grandmother")
    dead(g, "grandfather")
    link(g, "father", "grandmother", "grandfather")
    alive(g, "u1", "grandmother", "grandfather")
    dead(g, "u2", "grandmother", "grandfather")
    alive(g, "c1", "u2")
    alive(g, "c2", "u2")
    dead(g, "c3", "u2")
    alive(g, "c3-child", "c3")
    assert split(settled(g)) == {
        "u1": (Fraction(1, 2), UNCLES_AND_AUNTS),
        "c1": (Fraction(1, 4), UNCLES_AND_AUNTS),
        "c2": (Fraction(1, 4), UNCLES_AND_AUNTS),
    }


def test_with_no_uncle_or_aunt_alive_the_first_cousins_share_equally() -> None:
    g = graph()
    parents(g)
    dead(g, "grandmother")
    link(g, "father", "grandmother")
    dead(g, "u1", "grandmother")
    dead(g, "u2", "grandmother")
    alive(g, "c1", "u1")
    alive(g, "c2", "u2")
    alive(g, "c3", "u2")
    third = (Fraction(1, 3), FIRST_COUSINS)
    assert split(settled(g)) == {"c1": third, "c2": third, "c3": third}


def test_beyond_first_cousins_the_fewest_steps_take() -> None:
    """A great-grandparent is three steps away; a first cousin's child is five."""
    g = graph()
    parents(g)
    dead(g, "grandmother")
    link(g, "father", "grandmother")
    alive(g, "great-grandmother")
    link(g, "grandmother", "great-grandmother")
    dead(g, "u1", "grandmother")
    dead(g, "c1", "u1")
    alive(g, "c1-child", "c1")
    assert split(settled(g)) == {"great-grandmother": (Fraction(1), REMOTE_DEGREES)}


def test_relatives_at_the_same_remote_degree_share_equally() -> None:
    """Two second cousins, six steps each, with nobody nearer alive."""
    g = graph()
    parents(g)
    dead(g, "grandmother")
    link(g, "father", "grandmother")
    dead(g, "great-grandmother")
    link(g, "grandmother", "great-grandmother")
    dead(g, "great-uncle", "great-grandmother")
    dead(g, "c1", "great-uncle")
    alive(g, "second-1", "c1")
    alive(g, "second-2", "c1")
    half = (Fraction(1, 2), REMOTE_DEGREES)
    assert split(settled(g)) == {"second-1": half, "second-2": half}


def test_a_surviving_spouse_still_takes_alone() -> None:
    g = graph()
    g.add_person("s", "spouse", alive_on=LATER, sex="F")
    g.add_marriage("x", "s")
    parents(g, alive_too=True)
    assert {s.heir for s in settled(g).shares} == {"s"}


def test_a_parent_who_died_with_the_decedent_is_treated_as_dying_first() -> None:
    g = graph()
    alive(g, "mother")
    g.add_person("father", "father", died=DIED)
    link(g, "x", "mother", "father")
    g.add_simultaneous_death("x", "father")
    result = settled(g)
    assert split(result) == {"mother": (Fraction(1), PARENTS)}
    assert any(
        a.startswith("no evidence shows whether father or decedent died first")
        for a in result.assumptions
    )


def test_a_relative_reached_by_two_lines_is_refused() -> None:
    g = graph()
    parents(g)
    dead(g, "s1", "mother", "father")
    dead(g, "s2", "mother", "father")
    alive(g, "n", "s1", "s2")
    assert refused(g) == {"two_lines_of_descent"}


def test_before_1998_no_era_quotes_the_rule_so_parents_dont_take() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1990, 5, 1), date(1990, 5, 1)))
    alive(g, "mother")
    link(g, "x", "mother")
    assert refused(g) == {"no_heirs_in_scope"}


def test_a_share_by_degree_is_written_and_read_back_as_holdings() -> None:
    g = graph()
    parents(g, alive_too=True)
    g.add_holding("x", "home", "the home tract", 1, 1)
    settled(g)
    held = g.holdings("home", date(2012, 1, 1))
    assert {(h.owner, Fraction(h.num, h.den)) for h in held.owners} == {
        ("mother", Fraction(1, 2)),
        ("father", Fraction(1, 2)),
    }


@pytest.mark.parametrize("year", [2010, 2023])
def test_both_eras_that_quote_the_rule_apply_it(year: int) -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(year, 5, 1), date(year, 5, 1)))
    g.add_person("mother", "mother", alive_on=date(year + 1, 1, 1))
    link(g, "x", "mother")
    result = settled(g)
    assert result.era_id == ("ga-ocga-53-2-1" if year == 2010 else "ga-ocga-53-2-1-2022")
    assert result.person_checked


def test_a_cousin_the_record_cant_place_stops_an_uncle_split() -> None:
    """A dead uncle's only child, whose survival the record doesn't show, could take half."""
    g = graph()
    parents(g)
    dead(g, "grandmother")
    link(g, "father", "grandmother")
    alive(g, "aunt", "grandmother")
    dead(g, "uncle", "grandmother")
    g.add_person("cousin", "cousin")
    link(g, "cousin", "uncle")
    assert refused(g) == {"survivorship_unclear"}


def test_a_sibling_who_is_also_a_dead_siblings_child_is_refused() -> None:
    """s is a half-sibling through the father and the child of d, a half-sibling through the
    mother who died first: two lines, so s would take twice."""
    g = graph()
    parents(g)
    dead(g, "stepfather")
    alive(g, "t", "mother", "father")
    dead(g, "d", "mother", "stepfather")
    alive(g, "s", "father", "d")
    assert refused(g) == {"two_lines_of_descent"}


def test_two_lines_below_siblings_who_take_dont_stop_the_split() -> None:
    """Two living half-siblings, one through each parent, have a child together. Each sibling
    takes half and their child takes nothing, so the two lines to the child don't matter."""
    g = graph()
    parents(g)
    dead(g, "stepmother")
    dead(g, "stepfather")
    alive(g, "s1", "mother", "stepfather")
    alive(g, "s2", "father", "stepmother")
    alive(g, "n", "s1", "s2")
    half = (Fraction(1, 2), SIBLINGS)
    assert split(settled(g)) == {"s1": half, "s2": half}


def test_two_lines_below_the_first_cousins_dont_stop_an_uncle_split() -> None:
    """Only an uncle's or aunt's children can take under (c)(7), so two lines to a dead first
    cousin's child don't stop the aunt taking."""
    g = graph()
    parents(g)
    dead(g, "grandmother")
    link(g, "father", "grandmother")
    alive(g, "aunt", "grandmother")
    dead(g, "u1", "grandmother")
    dead(g, "u2", "grandmother")
    dead(g, "c1", "u1")
    dead(g, "c2", "u2")
    alive(g, "kid", "c1", "c2")
    assert split(settled(g)) == {"aunt": (Fraction(1), UNCLES_AND_AUNTS)}


def ancestors(g: Graph, count: int) -> None:
    """A line of `count` ancestors above x, each one's parent the next; only the last lives."""
    child = "x"
    for n in range(1, count + 1):
        (alive if n == count else dead)(g, f"a{n}")
        link(g, child, f"a{n}")
        child = f"a{n}"


def test_a_relative_thirty_generations_up_takes() -> None:
    g = graph()
    ancestors(g, 30)
    assert split(settled(g)) == {"a30": (Fraction(1), REMOTE_DEGREES)}


def test_a_relative_beyond_the_relative_reads_is_refused_by_name() -> None:
    g = graph()
    ancestors(g, 31)
    result = g.settle("x")
    assert isinstance(result, Refusal)
    assert [r.code for r in result.reasons] == ["descent_too_deep"]
    assert "30 generations" in result.reasons[0].message


def test_a_store_whose_quotes_differ_from_the_rule_book_is_refused() -> None:
    """The engine cites the rule book's quotes, so a store holding other quotes for the era
    would write shares whose citation the store can't read back."""
    g = graph()
    alive(g, "mother")
    link(g, "x", "mother")
    g.query(
        "MATCH (:Rule {id: 'ga-ocga-53-2-1'})-[:QUOTES {id: 'parents-second-degree'}]->(q:Quote)"
        " DETACH DELETE q"
    )
    result = g.settle("x")
    assert isinstance(result, Refusal)
    assert [r.code for r in result.reasons] == ["unverified_era"]
    assert "rules/georgia.json" in result.reasons[0].message


def test_a_store_whose_quote_text_differs_from_the_rule_book_is_refused() -> None:
    """Each quote's SHA-256 is its source file's, shared by every quote from that file, so the
    check compares the text too."""
    g = graph()
    alive(g, "mother")
    link(g, "x", "mother")
    g.query(
        "MATCH (:Rule {id: 'ga-ocga-53-2-1'})-[:QUOTES {id: 'parents-second-degree'}]->(q:Quote)"
        " SET q.text = 'other words'"
    )
    result = g.settle("x")
    assert isinstance(result, Refusal)
    assert [r.code for r in result.reasons] == ["unverified_era"]


@pytest.mark.parametrize(
    ("died", "alive_on", "expected"),
    [
        ((date(2010, 4, 30), date(2010, 4, 30)), None, {"aunt": Fraction(1)}),
        ((date(2012, 1, 1), date(2012, 1, 1)), date(2010, 4, 30), None),
    ],
    ids=["cousin-died-first", "cousin-seen-alive-before-the-death"],
)
def test_a_death_before_places_a_cousin_and_a_sighting_doesnt(
    died: tuple[date, date], alive_on: date | None, expected: dict[str, Fraction] | None
) -> None:
    """The cousin's birth range runs past the death. A death before it shows the cousin was
    born first. A day seen alive doesn't: a sighting can contradict the family in too many ways
    to prove the birth order, so the death refuses."""
    g = graph()
    parents(g)
    dead(g, "grandmother")
    link(g, "father", "grandmother")
    alive(g, "aunt", "grandmother")
    dead(g, "uncle", "grandmother")
    g.add_person(
        "cousin",
        "cousin",
        born=(date(2009, 1, 1), date(2010, 12, 31)),
        died=died,
        alive_on=alive_on,
    )
    link(g, "cousin", "uncle")
    if expected is None:
        assert refused(g) == {"birth_unclear"}
    else:
        assert {heir: f for heir, (f, _) in split(settled(g)).items()} == expected


def test_two_lines_to_a_dead_relative_who_left_nobody_dont_block() -> None:
    """z is a half-sibling through the father and the child of d, a half-sibling through the
    mother. Both died first and z left no one, so neither line can pass a share."""
    g = graph()
    parents(g)
    dead(g, "stepfather")
    alive(g, "s", "mother", "father")
    dead(g, "d", "mother", "stepfather")
    dead(g, "z", "father", "d")
    assert split(settled(g)) == {"s": (Fraction(1), SIBLINGS)}


def test_the_links_named_are_the_ones_the_share_passes_through() -> None:
    """n is the child of a living half-sibling l and a dead half-sibling d. n takes d's half,
    so the result names n's link to d, not to l."""
    g = graph()
    dead(g, "a")
    dead(g, "b")
    link(g, "x", "a", "b")
    dead(g, "other-1")
    dead(g, "other-2")
    alive(g, "l", "a", "other-1")
    dead(g, "d", "b", "other-2")
    alive(g, "n", "l", "d")
    result = settled(g)
    assert split(result) == {"l": (Fraction(1, 2), SIBLINGS), "n": (Fraction(1, 2), SIBLINGS)}
    assert any(a.startswith("n is treated as a birth child of d:") for a in result.assumptions)
    assert not any(a.startswith("n is treated as a birth child of l:") for a in result.assumptions)


def test_a_route_past_the_bound_refuses_even_when_a_short_route_reaches_the_same_person() -> None:
    """The common ancestor is three steps up through the father and four through the mother,
    with 27 more above it: 30 by the short route, 31 by the long one. A long route can be the one
    a share passes down (the next test), so any route past the reads refuses."""
    g = graph()
    alive(g, "mother")
    dead(g, "father")
    link(g, "x", "mother", "father")
    dead(
        g,
        "p1",
    )
    link(g, "father", "p1")
    dead(g, "m1")
    link(g, "mother", "m1")
    dead(g, "m2")
    link(g, "m1", "m2")
    dead(g, "common")
    link(g, "p1", "common")
    link(g, "m2", "common")
    child = "common"
    for n in range(1, 28):
        dead(g, f"top{n}")
        link(g, child, f"top{n}")
        child = f"top{n}"
    assert refused(g) == {"descent_too_deep"}


@pytest.mark.parametrize(("links", "expected"), [(30, "split"), (31, "refused")])
def test_a_share_carried_down_a_long_line_is_never_cut_off(links: int, expected: str) -> None:
    """h is the living child of b, a living sibling, two links below the parents, and the end of
    a line from a, a dead sibling, `links` links below them, everyone between a and h dead. h
    takes a's half. At 31 links the relative reads can't follow a's line, so it refuses rather
    than give b everything."""
    g = graph()
    parents(g)
    alive(g, "b", "mother", "father")
    dead(g, "a", "mother", "father")
    above = "a"
    for n in range(1, links - 1):
        dead(g, f"line{n}", above)
        above = f"line{n}"
    alive(g, "h", "b", above)
    if expected == "split":
        assert split(settled(g)) == {
            "b": (Fraction(1, 2), SIBLINGS),
            "h": (Fraction(1, 2), SIBLINGS),
        }
    else:
        assert refused(g) == {"descent_too_deep"}


def test_a_day_alive_before_every_possible_birth_proves_nothing() -> None:
    """Born between May 31 and June 2, 2010, seen alive on May 1 and dead on June 3: the sighting
    contradicts the birth range, so the birth still overlaps the death on June 1."""
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(2010, 6, 1), date(2010, 6, 1)))
    g.add_person(
        "c",
        "child",
        born=(date(2010, 5, 31), date(2010, 6, 2)),
        alive_on=date(2010, 5, 1),
        died=(date(2010, 6, 3), date(2010, 6, 3)),
    )
    g.add_child("c", "x")
    assert refused(g) == {"birth_unclear"}


def test_a_death_together_that_cant_change_the_shares_needs_no_survivorship_rule() -> None:
    """x and a sibling died together in 1997, asked under the 1998 era. No simultaneous-death
    rule covers 1997, but the living parent takes everything whichever died first."""
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1997, 6, 1), date(1997, 6, 1)))
    alive(g, "mother")
    link(g, "x", "mother")
    g.add_person(
        "s", "sibling", born=(date(1980, 1, 1), date(1980, 1, 1)), died=(date(1997, 6, 1),) * 2
    )
    link(g, "s", "mother")
    g.add_simultaneous_death("x", "s")
    (scenario,) = g.what_if(death="x", era="ga-ocga-53-2-1").scenarios
    ((marked,),) = [scenario.settlements]
    assert {(s.heir, s.num, s.den) for s in marked.value.shares} == {("mother", 1, 1)}


def test_a_dead_uncles_grandchild_doesnt_count_as_a_second_line() -> None:
    """u is an uncle and the child of another uncle. Both uncles and u's only child died first;
    u's living grandchild can't take under (c)(7), so the aunt still takes."""
    g = graph()
    parents(g)
    dead(g, "grandmother")
    link(g, "father", "grandmother")
    alive(g, "aunt", "grandmother")
    dead(g, "u1", "grandmother")
    dead(g, "u", "grandmother", "u1")
    dead(g, "u-child", "u")
    alive(g, "u-grandchild", "u-child")
    assert split(settled(g)) == {"aunt": (Fraction(1), UNCLES_AND_AUNTS)}


def test_a_sighting_before_a_parents_birth_proves_nothing() -> None:
    """c's birth range runs from 1960 to after the death in 2010, and c was seen in 1965, five
    years before the parent who died was born. The sighting proves nothing, so it refuses."""
    g = Graph.new()
    g.add_person(
        "x", "decedent", born=(date(1970, 1, 1), date(1970, 1, 1)), died=(date(2010, 6, 1),) * 2
    )
    alive(g, "c1", "x")
    g.add_person(
        "c",
        "child",
        born=(date(1960, 1, 1), date(2010, 6, 2)),
        alive_on=date(1965, 1, 1),
        died=(date(2010, 6, 3), date(2010, 6, 3)),
    )
    link(g, "c", "x")
    assert refused(g) == {"birth_unclear"}


def test_a_route_back_down_the_line_it_went_up_counts_toward_the_bound() -> None:
    """x has 30 ancestors in one line. Up 30 to the oldest and back down 29 to the parent, a dead
    sibling and the sibling's child is 31 links, sharing the line's links both ways."""
    g = graph()
    child = "x"
    for n in range(1, 31):
        dead(g, f"a{n}")
        link(g, child, f"a{n}")
        child = f"a{n}"
    dead(g, "s", "a1")
    alive(g, "n", "s")
    assert refused(g) == {"descent_too_deep"}


HALF_UNCLE = r"""
from datetime import date
from everyheir.engine import Graph
g = Graph.new()
died, before, later = (date(2010, 5, 1),) * 2, (date(2001, 3, 1),) * 2, date(2015, 1, 1)
g.add_person("x", "decedent", died=died, sex="M")
for pid in ("p", "q", "gp1", "gp2", "gq1", "gq2"):
    g.add_person(pid, pid, died=before)
for child, parents in (("x", "pq"), ("p", ("gp1", "gp2")), ("q", ("gq1", "gq2"))):
    for parent in parents:
        g.add_child(child, parent)
g.add_person("u", "u", alive_on=later)
g.add_child("u", "gp1")
g.add_child("u", "gq1")
result = g.settle("x")
print([a for a in result.assumptions if "half-blood" in a])
"""


def test_the_half_blood_line_names_the_same_parent_whatever_the_hash_seed() -> None:
    """u is a half-sibling of both of the decedent's parents, p and q. The line names one of
    them. Which one must not depend on Python's hash seed: it's the last in sorted order, q, as
    the phones take it."""
    import os
    import subprocess
    import sys

    lines = set()
    for seed in ("0", "1", "2"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        run = subprocess.run(
            [sys.executable, "-c", HALF_UNCLE], capture_output=True, text=True, env=env, check=True
        )
        lines.add(run.stdout)
    (line,) = lines
    assert line.startswith("['u has one parent in common with q in the record;"), line


@pytest.mark.parametrize("q_first", [True, False], ids=["q-then-p", "p-then-q"])
def test_two_equally_short_chains_cite_the_same_one_in_any_entry_order(q_first: bool) -> None:
    """u is reached from x through p, a and g, and through q, b and g: both four steps. Which
    chain the "birth child" lines cite must not depend on the order the links were entered,
    since the page and the phones enter them in another order. The path lists sort the tie, so
    it's the chain through p."""
    g = graph()
    for pid in ("p", "q", "a", "b", "g"):
        dead(g, pid)
    link(g, "x", *(("q", "p") if q_first else ("p", "q")))
    if q_first:
        link(g, "q", "b")
        link(g, "p", "a")
    else:
        link(g, "p", "a")
        link(g, "q", "b")
    link(g, "a", "g")
    link(g, "b", "g")
    alive(g, "u", "g")
    result = settled(g)
    assert split(result) == {"u": (Fraction(1), REMOTE_DEGREES)}
    cited = [
        a.split(" is treated as a birth child of ")[1].split(":")[0]
        for a in result.assumptions
        if " is treated as a birth child of " in a
    ]
    assert cited == ["p", "a", "g", "g"], cited
