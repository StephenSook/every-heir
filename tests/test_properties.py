"""Random family shapes: the graph engine must agree with a plain recursive split of the tree.

The tree is generated in Python, entered into Relate, and settled through the Cypher reads.
The expected shares come straight from the generated tree, without the graph, so a wrong
traversal, a wrong status, or a wrong count of live lines shows up as a disagreement.
Every family here has clean dates, so the only refusals expected are the two the statute
itself leaves to other rules: no spouse and no surviving line, or no spouse and no surviving
child.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction

from hypothesis import given, settings
from hypothesis import strategies as st

from everyheir.engine import Graph, Refusal, Settlement

DEATH = (date(2010, 5, 1), date(2010, 5, 1))
EARLIER = (date(2004, 2, 1), date(2004, 2, 1))
ALIVE = date(2016, 1, 1)


@dataclass
class Node:
    survives: bool
    kids: list[Node] = field(default_factory=list)


def nodes(depth: int) -> st.SearchStrategy[Node]:
    if depth == 0:
        return st.builds(Node, survives=st.booleans())
    return st.builds(
        Node,
        survives=st.booleans(),
        kids=st.lists(st.deferred(lambda: nodes(depth - 1)), max_size=3),
    )


def is_live(node: Node) -> bool:
    return node.survives or any(is_live(k) for k in node.kids)


def expected(spouse: bool, children: list[Node]) -> dict[str, Fraction] | str:
    lines = [(i, c) for i, c in enumerate(children) if is_live(c)]
    if not spouse and not lines:
        return "no_heirs_in_scope"
    if not spouse and not any(c.survives for c in children):
        return "all_children_predeceased"
    out: dict[str, Fraction] = {}
    rest = Fraction(1)
    if spouse:
        if not lines:
            return {"s": Fraction(1)}
        share = max(Fraction(1, len(lines) + 1), Fraction(1, 3))
        out["s"] = share
        rest -= share

    def give(prefix: str, kids: list[tuple[int, Node]], amount: Fraction) -> None:
        for i, kid in kids:
            kid_id = f"{prefix}.{i}"
            part = amount / len(kids)
            if kid.survives:
                out[kid_id] = part
            else:
                give(kid_id, [(j, k) for j, k in enumerate(kid.kids) if is_live(k)], part)

    give("d", lines, rest)
    return out


def enter(g: Graph, parent: str, prefix: str, kids: list[Node]) -> None:
    for i, kid in enumerate(kids):
        kid_id = f"{prefix}.{i}"
        if kid.survives:
            g.add_person(kid_id, kid_id, alive_on=ALIVE)
        else:
            g.add_person(kid_id, kid_id, died=EARLIER)
        g.add_child(kid_id, parent)
        # Only the descendants of someone who died first can inherit; others are not entered,
        # because a person born to a survivor after the death would need a birth date.
        if not kid.survives:
            enter(g, kid_id, kid_id, kid.kids)


@settings(max_examples=60, deadline=None)
@given(spouse=st.booleans(), children=st.lists(nodes(2), max_size=20))
def test_the_graph_engine_matches_a_plain_recursive_split(
    spouse: bool, children: list[Node]
) -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=DEATH)
    if spouse:
        g.add_person("s", "spouse", alive_on=ALIVE, sex="F")
        g.add_marriage("x", "s")
    enter(g, "x", "d", children)
    want = expected(spouse, children)
    got = g.settle("x")
    if isinstance(want, str):
        assert isinstance(got, Refusal)
        assert {r.code for r in got.reasons} == {want}
        return
    assert isinstance(got, Settlement), got
    shares = {s.heir: Fraction(s.num, s.den) for s in got.shares}
    assert shares == want
    assert sum(shares.values()) == 1
