"""A marriage inside one line is refused at entry, in either order of entry.

A person married to their own ancestor or descendant (within 30 generations, the bound every
descent read follows) would inherit twice from one death: once as the spouse, once in the line.
The property test found it: a child entered as the decedent's spouse took 1/2 as spouse and 1/2
as child. Cousins are not in one line, so a cousin marriage stays legal and still settles. The
people here are role names, test fixtures, not evidence.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from fractions import Fraction

import pytest

from everyheir.engine import Graph, Refused, Settlement

DIED = (date(2010, 5, 1), date(2010, 5, 1))
EARLIER = (date(2004, 2, 1), date(2004, 2, 1))
ALIVE = date(2016, 1, 1)
STATE = "MATCH (n) OPTIONAL MATCH (n)-[r]->(m) RETURN properties(n) AS n, type(r) AS t, m.id AS m"


def state(g: Graph) -> list[str]:
    return sorted(repr(sorted(row.items())) for row in g.query(STATE))


def refused_unchanged(g: Graph, call: Callable[[], None]) -> None:
    before = state(g)
    with pytest.raises(Refused) as caught:
        call()
    assert caught.value.code == "married_in_line"
    assert state(g) == before


def people(g: Graph, *ids: str) -> None:
    g.add_person("x", "decedent", died=DIED, sex="M")
    for pid in ids:
        g.add_person(pid, pid, alive_on=ALIVE, sex="F")


def test_a_child_cannot_then_marry_their_parent() -> None:
    g = Graph.new()
    people(g, "c")
    g.add_child("c", "x")
    refused_unchanged(g, lambda: g.add_marriage("x", "c"))
    refused_unchanged(g, lambda: g.add_marriage("c", "x"))


def test_a_spouse_cannot_then_be_linked_as_a_child() -> None:
    g = Graph.new()
    people(g, "s")
    g.add_marriage("x", "s")
    refused_unchanged(g, lambda: g.add_child("s", "x"))


def test_a_grandchild_is_refused_in_either_order() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=DIED, sex="M")
    g.add_person("c", "child", died=EARLIER)
    g.add_person("gc", "grandchild", alive_on=ALIVE, sex="F")
    g.add_child("c", "x")
    g.add_child("gc", "c")
    refused_unchanged(g, lambda: g.add_marriage("gc", "x"))

    h = Graph.new()
    h.add_person("x", "decedent", died=DIED, sex="M")
    h.add_person("c", "child", died=EARLIER)
    h.add_person("gc", "grandchild", alive_on=ALIVE, sex="F")
    h.add_marriage("x", "gc")
    h.add_child("c", "x")
    # This link would put the married pair x and gc in one line, two generations apart.
    refused_unchanged(h, lambda: h.add_child("gc", "c"))


def test_a_link_above_the_married_pair_is_refused_too() -> None:
    """x and gc married first, gc's line entered from the top: the last link closes the line."""
    g = Graph.new()
    g.add_person("x", "decedent", died=DIED, sex="M")
    g.add_person("c", "child", died=EARLIER)
    g.add_person("gc", "grandchild", alive_on=ALIVE, sex="F")
    g.add_marriage("x", "gc")
    g.add_child("gc", "c")
    refused_unchanged(g, lambda: g.add_child("c", "x"))


def test_a_first_cousin_marriage_still_settles() -> None:
    """x and s are first cousins: their parents are siblings. x dies leaving s and a child."""
    g = Graph.new()
    g.add_person("gp", "grandparent", died=EARLIER)
    g.add_person("px", "x's parent", died=EARLIER)
    g.add_person("ps", "s's parent", died=EARLIER)
    g.add_person("x", "decedent", died=DIED, sex="M")
    g.add_person("s", "spouse, a first cousin", alive_on=ALIVE, sex="F")
    g.add_person("k", "their child", alive_on=ALIVE)
    g.add_child("px", "gp")
    g.add_child("ps", "gp")
    g.add_child("x", "px")
    g.add_child("s", "ps")
    g.add_marriage("x", "s")
    g.add_child("k", "x")
    g.add_child("k", "s")
    result = g.settle("x")
    assert isinstance(result, Settlement), result
    got = {s.heir: Fraction(s.num, s.den) for s in result.shares}
    assert got == {"s": Fraction(1, 2), "k": Fraction(1, 2)}


def test_unrelated_people_and_siblings_in_law_still_marry() -> None:
    g = Graph.new()
    people(g, "s", "c")
    g.add_child("c", "x")
    g.add_marriage("x", "s")
    g.add_person("cs", "child's spouse", alive_on=ALIVE)
    g.add_marriage("c", "cs")
    assert isinstance(g.settle("x"), Settlement)
