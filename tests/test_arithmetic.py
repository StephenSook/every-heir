"""Exact share arithmetic inside Relate's 64-bit integers.

Relate integers are int64. Summing fractions by multiplying every denominator overflows at
about 13 children with a spouse, so the Cypher sums reduce after each addition. A share that
truly cannot fit in 64 bits is refused by name, never raised as a crash.
"""

from __future__ import annotations

from datetime import date
from fractions import Fraction

import pytest

from everyheir.engine import Graph, Refusal, Settlement, ShareRangeError

DEATH = (date(2010, 5, 1), date(2010, 5, 1))
EARLIER = (date(2004, 2, 1), date(2004, 2, 1))
ALIVE = date(2016, 1, 1)


def children_family(n: int, spouse: bool) -> Graph:
    g = Graph.new()
    g.add_person("x", "decedent", died=DEATH)
    g.add_holding("x", "home", "home place", 1, 1)
    if spouse:
        g.add_person("s", "spouse", alive_on=ALIVE, sex="F")
        g.add_marriage("x", "s")
    for i in range(n):
        g.add_person(f"c{i}", f"child {i}", alive_on=ALIVE)
        g.add_child(f"c{i}", "x")
    return g


@pytest.mark.parametrize(("n", "spouse"), [(13, True), (16, False), (20, True), (40, False)])
def test_many_children_settle_and_sum_to_exactly_one(n: int, spouse: bool) -> None:
    g = children_family(n, spouse)
    result = g.settle("x")
    assert isinstance(result, Settlement), result
    shares = {s.heir: Fraction(s.num, s.den) for s in result.shares}
    assert sum(shares.values()) == 1
    held = g.holdings("home", date(2012, 1, 1))
    assert held.total == 1
    assert {h.owner: Fraction(h.num, h.den) for h in held.owners} == shares


def test_a_share_too_small_for_64_bits_is_refused_by_name() -> None:
    """Fifteen generations of 20 lines each leave the deepest heirs 1/20**15 each."""
    g = Graph.new()
    g.add_person("x", "decedent", died=DEATH)
    parent = "x"
    for level in range(1, 16):
        for i in range(19 if level < 15 else 20):
            kid = f"l{level}-{i}"
            g.add_person(kid, kid, alive_on=ALIVE)
            g.add_child(kid, parent)
        if level < 15:
            line = f"l{level}-line"
            g.add_person(line, line, died=EARLIER)
            g.add_child(line, parent)
            parent = line
    result = g.settle("x")
    assert isinstance(result, Refusal), result
    assert {r.code for r in result.reasons} == {"share_arithmetic_out_of_range"}


def test_a_cousin_marriage_adds_every_path_to_the_heir_they_share() -> None:
    """G leaves 13 children. Two grandchildren, one through each of two children, marry; their
    child Z inherits through both lines and through the marriage, three paths in all."""
    g = Graph.new()
    g.add_person("g", "grandparent", died=(date(2001, 1, 1), date(2001, 1, 1)))
    g.add_holding("g", "farm", "the farm", 1, 1)
    for i in range(13):
        died = (date(2003, 1, 1 + i), date(2003, 1, 1 + i)) if i < 2 else None
        alive_on = date(2002, 1, 1) if i < 2 else date(2020, 1, 1)
        g.add_person(f"c{i}", f"child {i}", died=died, alive_on=alive_on)
        g.add_child(f"c{i}", "g")
    born_a, born_b = date(1975, 1, 1), date(1976, 1, 1)
    g.add_person("a", "grandchild a", born=(born_a, born_a), died=(date(2005, 1, 1),) * 2)
    g.add_person("b", "grandchild b", born=(born_b, born_b), died=(date(2007, 1, 1),) * 2)
    g.add_child("a", "c0")
    g.add_child("b", "c1")
    g.add_marriage("a", "b")
    g.add_person("z", "their child", born=(date(2004, 1, 1),) * 2, alive_on=ALIVE)
    g.add_child("z", "a")
    g.add_child("z", "b")
    for decedent in ("g", "c0", "c1", "a", "b"):
        result = g.settle(decedent)
        assert isinstance(result, Settlement), result
    held = g.holdings("farm", date(2020, 1, 1))
    got = {h.owner: Fraction(h.num, h.den) for h in held.owners}
    assert got["z"] == Fraction(2, 13)
    assert next(h.paths for h in held.owners if h.owner == "z") == 3
    assert held.total == 1


def test_a_holding_whose_path_product_leaves_64_bits_raises_a_named_error() -> None:
    """Fourteen generations of 20 lines leave the deepest heir 1/20**14, which fits. When that
    heir dies leaving 20 children, each path's product is 1/20**15, which does not."""
    g = Graph.new()
    g.add_person("x", "decedent", died=DEATH)
    g.add_holding("x", "home", "home place", 1, 1)
    parent = "x"
    for level in range(1, 15):
        for i in range(19):
            kid = f"l{level}-{i}"
            g.add_person(kid, kid, alive_on=ALIVE)
            g.add_child(kid, parent)
        line = f"l{level}-line"
        line_died = EARLIER if level < 14 else (date(2012, 1, 1), date(2012, 1, 1))
        g.add_person(line, line, died=line_died)
        g.add_child(line, parent)
        parent = line
    for i in range(20):
        kid = f"last-{i}"
        g.add_person(kid, kid, alive_on=ALIVE)
        g.add_child(kid, parent)
    assert isinstance(g.settle("x"), Settlement)
    assert isinstance(g.settle(parent), Settlement)
    with pytest.raises(ShareRangeError):
        g.holdings("home", date(2013, 1, 1))
