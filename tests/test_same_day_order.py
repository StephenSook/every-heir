"""Two deaths on the same day. When one of the two could inherit from the other (a parent and a
child, or spouses), the engine can't tell who survived and refuses survivorship_unclear, whichever
death it settles first. When neither inherits from the other, the order still decides which death
a run stops at, so cypher/deaths.cypher breaks the tie by name and then id: a family file settles
the same way on every client, whatever ids the client gives its people."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

import pytest

from everyheir import fromempty
from everyheir.cypher import query
from everyheir.engine import Graph, Refusal
from everyheir.rules import load_rules

DAY = (date(2012, 6, 1), date(2012, 6, 1))
ALIVE = date(2015, 1, 1)


@contextmanager
def graph() -> Iterator[Graph]:
    g = Graph.new(book=load_rules())
    try:
        yield g
    finally:
        g.close()


def codes(result: object) -> set[str]:
    assert isinstance(result, Refusal), result
    return {reason.code for reason in result.reasons}


def parent_and_child(g: Graph, parent: str, child: str) -> None:
    """A parent and a child who die the same day. The child leaves a child of their own."""
    g.add_person(parent, f"decedent {parent}", died=DAY, sex="M")
    g.add_holding(parent, "home", "the home place", 1, 1)
    g.add_person(child, f"child {child}", died=DAY)
    g.add_child(child, parent)
    g.add_person("g", "grandchild 1", alive_on=ALIVE)
    g.add_child("g", child)


def spouses(g: Graph, a: str, b: str) -> None:
    g.add_person(a, f"decedent {a}", died=DAY, sex="M")
    g.add_person(b, f"spouse {b}", died=DAY, sex="F")
    g.add_marriage(a, b)
    g.add_holding(a, "home", "the home place", 1, 2)
    g.add_holding(b, "home", "the home place", 1, 2)
    g.add_person("k", "child 1", alive_on=ALIVE)
    g.add_child("k", a)
    g.add_child("k", b)


@pytest.mark.parametrize("first", ["parent", "child"])
def test_a_parent_and_child_who_die_the_same_day_refuse_whichever_settles_first(first: str) -> None:
    with graph() as g:
        parent_and_child(g, "p", "c")
        if first == "child":
            g.settle("c")
        assert codes(g.settle("p")) == {"survivorship_unclear"}


@pytest.mark.parametrize("first", ["a", "b"])
def test_spouses_who_die_the_same_day_refuse_whichever_settles_first(first: str) -> None:
    with graph() as g:
        spouses(g, "a", "b")
        assert codes(g.settle(first)) == {"survivorship_unclear"}


@pytest.mark.parametrize(("x", "y"), [("p", "c"), ("c", "p")])
def test_a_run_in_date_order_stops_on_survivorship_whatever_the_ids(x: str, y: str) -> None:
    """The same family with its ids swapped stops at the same death for the same reason."""
    with graph() as g:
        parent_and_child(g, x, y)
        got = fromempty.settle_all(g)
    assert got["refused_codes"] == ["survivorship_unclear"] and got["death"] == x


@pytest.mark.parametrize("entered", [["c3", "c4"], ["c4", "c3"]])
def test_same_day_deaths_are_read_by_name_then_id(entered: list[str]) -> None:
    """The ids run the other way from the names, so an order by id would read child 4 first."""
    names = {"c3": "child 4", "c4": "child 3"}
    with graph() as g:
        for pid in entered:
            g.add_person(pid, names[pid], died=DAY)
        rows = g.query(query("deaths"))
    assert [r["name"] for r in rows] == ["child 3", "child 4"]


def test_the_vector_stops_at_the_same_death_whichever_was_entered_first() -> None:
    """In vectors/from-empty.json the two children who die the same day are entered with ids in
    the other order from their names. The run stops at the first by name."""
    steps = fromempty.document(load_rules())["steps"]
    (run,) = [s for s in steps if s["call"] == "settle_all"]
    entered = [
        s["args"]["id"]
        for s in steps
        if s["call"] == "add_person" and s["args"].get("died") == fromempty.SAME_DAY
    ]
    names = {s["args"]["id"]: s["args"]["name"] for s in steps if s["call"] == "add_person"}
    assert entered == sorted(entered, key=lambda i: names[i], reverse=True)
    first = min(entered, key=lambda i: names[i])
    assert run["expect"]["death"] == first and run["expect"]["refused_codes"]
    assert [d["person"] for d in run["expect"]["settled"]] == ["p"]
