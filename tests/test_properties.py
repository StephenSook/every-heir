"""Random family shapes: the graph engine must agree with a plain recursive split of the tree.

The tree is generated in Python, entered into Relate, and settled through the Cypher reads.
The expected shares come straight from the generated tree, without the graph, so a wrong
traversal, a wrong status, or a wrong count of live lines shows up as a disagreement.
Every family here has clean dates, so the only refusals expected are the two the statute
itself leaves to other rules: no spouse and no surviving line, or no spouse and no surviving
child.
"""

from __future__ import annotations

import os
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction
from typing import Any

from hypothesis import example, given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from everyheir.engine import DESCENT_BOUND, Graph, Refusal, Refused, Settlement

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
@given(spouse=st.booleans(), children=st.lists(nodes(4), max_size=20))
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


def line_of(generations: int) -> Node:
    """A line `generations` deep: each generation died before the decedent, the last survives."""
    node = Node(survives=True)
    for _ in range(generations - 1):
        node = Node(survives=False, kids=[node])
    return node


def depth(node: Node) -> int:
    """How many generations down the deepest live person in this line stands."""
    below = [depth(k) for k in node.kids if is_live(k)] if not node.survives else []
    return 1 + max(below, default=0)


@settings(max_examples=40, deadline=None)
@example(spouse=False, others=[], generations=DESCENT_BOUND, at=0)
@example(spouse=True, others=[Node(survives=True)], generations=DESCENT_BOUND + 1, at=1)
@given(
    spouse=st.booleans(),
    others=st.lists(nodes(1), max_size=4),
    generations=st.integers(min_value=1, max_value=DESCENT_BOUND + 1),
    at=st.integers(min_value=0, max_value=4),
)
def test_a_long_line_inherits_down_to_the_bound_and_is_refused_past_it(
    spouse: bool, others: list[Node], generations: int, at: int
) -> None:
    children = list(others)
    children.insert(min(at, len(children)), line_of(generations))
    g = Graph.new()
    g.add_person("x", "decedent", died=DEATH)
    if spouse:
        g.add_person("s", "spouse", alive_on=ALIVE, sex="F")
        g.add_marriage("x", "s")
    enter(g, "x", "d", children)
    got = g.settle("x")
    if max(depth(c) for c in children if is_live(c)) > DESCENT_BOUND:
        assert isinstance(got, Refusal), got
        assert [r.code for r in got.reasons] == ["descent_too_deep"]
        return
    want = expected(spouse, children)
    if isinstance(want, str):
        assert isinstance(got, Refusal), got
        assert {r.code for r in got.reasons} == {want}
        return
    assert isinstance(got, Settlement), got
    assert {s.heir: Fraction(s.num, s.den) for s in got.shares} == want


@st.composite
def messy_family(draw: st.DrawFn) -> dict[str, object]:
    """Any death date from 1850 to 2021 (so every era, gap and unread era), date ranges, people
    whose survival is unknown or unclear, two spouses, and links the engine refuses."""
    start = date(draw(st.integers(1850, 2021)), draw(st.integers(1, 12)), 15)
    width = draw(st.sampled_from([0, 0, 0, 30, 400]))
    people = []
    for i in range(draw(st.integers(0, 12))):
        people.append(
            {
                "id": f"p{i}",
                "when": draw(st.sampled_from(["alive", "before", "overlap", "after", "unknown"])),
                "sex": draw(st.sampled_from([None, "F", "M"])),
                "parent": draw(st.integers(-1, i - 1)) if draw(st.integers(0, 9)) else i,
                "marries_x": draw(st.integers(0, 6)) == 0,
            }
        )
    return {
        "died": (start, start + timedelta(days=width)),
        "people": people,
        "sex": draw(st.sampled_from([None, "F", "M"])),
    }


def enter_messy(g: Graph, family: dict[str, Any]) -> None:
    lo, hi = family["died"]
    g.add_person("x", "decedent", died=(lo, hi), sex=family["sex"])
    for p in family["people"]:
        when = {
            "alive": {"alive_on": hi + timedelta(days=3650)},
            "before": {"died": (lo - timedelta(days=4000), lo - timedelta(days=4000))},
            "overlap": {"died": (lo, hi)},
            "after": {"died": (hi + timedelta(days=200), hi + timedelta(days=200))},
            "unknown": {},
        }[p["when"]]
        parent = "x" if p["parent"] == -1 else f"p{p['parent']}"
        # Entry may refuse (a self link, a date that cannot be): only settle must never raise.
        with suppress(Refused):
            g.add_person(p["id"], p["id"], sex=p["sex"], **when)
        with suppress(Refused):
            g.add_child(p["id"], parent)
        if p["marries_x"]:
            with suppress(Refused):
                g.add_marriage("x", p["id"])


@settings(max_examples=80, deadline=None)
@given(family=messy_family())
def test_settle_never_raises(family: dict[str, Any]) -> None:
    g = Graph.new()
    enter_messy(g, family)
    got = g.settle("x")
    assert isinstance(got, Settlement | Refusal), got
    if isinstance(got, Refusal):
        assert got.reasons and all(r.code for r in got.reasons)
        return
    parts = [Fraction(s.num, s.den) for s in got.shares]
    assert sum(parts) == 1
    assert all(0 < part <= 1 for part in parts)
    assert len({s.heir for s in got.shares}) == len(got.shares)


EVERYTHING = (
    "MATCH (n) OPTIONAL MATCH (n)-[r]->(m) "
    "RETURN labels(n) AS labels, properties(n) AS props, type(r) AS type, "
    "properties(r) AS rprops, m.id AS to"
)


class FamilyMachine(RuleBasedStateMachine):
    """Facts go in one call at a time, and the decedent is settled at any point. After every
    step the decedent's shares, if any, sum to exactly 1, and any call the engine refuses
    leaves the whole graph as it was."""

    def __init__(self) -> None:
        super().__init__()
        self.g = Graph.new()
        self.g.add_person("x", "decedent", died=DEATH)
        self.may_have_children = ["x"]
        self.made = 0

    def state(self) -> list[str]:
        return sorted(repr(sorted(row.items())) for row in self.g.query(EVERYTHING))

    def attempt(self, call: Any) -> bool:
        before = self.state()
        try:
            call()
        except Refused:
            assert self.state() == before
            return False
        return True

    @rule(pick=st.integers(0, 1000), survives=st.booleans())
    def add_descendant(self, pick: int, survives: bool) -> None:
        parent = self.may_have_children[pick % len(self.may_have_children)]
        pid = f"p{self.made}"
        self.made += 1
        dates = {"alive_on": ALIVE} if survives else {"died": EARLIER}
        entered = self.attempt(lambda: self.g.add_person(pid, pid, **dates))
        if entered and self.attempt(lambda: self.g.add_child(pid, parent)) and not survives:
            self.may_have_children.append(pid)

    @rule(sex=st.sampled_from(["F", "M"]))
    def add_spouse(self, sex: str) -> None:
        sid = f"s{self.made}"
        self.made += 1
        if self.attempt(lambda: self.g.add_person(sid, sid, alive_on=ALIVE, sex=sex)):
            self.attempt(lambda: self.g.add_marriage("x", sid))

    @rule(pick=st.integers(0, 1000))
    def add_a_link_the_engine_refuses(self, pick: int) -> None:
        someone = self.may_have_children[pick % len(self.may_have_children)]
        # The decedent as a child of their own descendant, or anyone as their own child.
        child = "x" if someone != "x" else someone
        assert not self.attempt(lambda: self.g.add_child(child, someone))

    @rule()
    def settle(self) -> None:
        before = self.state()
        got = self.g.settle("x")
        if isinstance(got, Refusal):
            assert self.state() == before

    @invariant()
    def shares_sum_to_one(self) -> None:
        rows = self.g.query(
            "MATCH (:Person {id: 'x'})-[e:PASSED_TO]->() RETURN e.num AS num, e.den AS den"
        )
        parts = [Fraction(int(r["num"]), int(r["den"])) for r in rows]
        assert not parts or sum(parts) == 1
        assert all(0 < part <= 1 for part in parts)

    def teardown(self) -> None:
        self.g.close()


TestFamilyMachine = FamilyMachine.TestCase
TestFamilyMachine.settings = settings(max_examples=30, stateful_step_count=15, deadline=None)


def test_ci_runs_the_property_tests_derandomized() -> None:
    profile = settings.get_profile("ci")
    assert profile.derandomize and profile.database is None
    # The loaded profile follows the CI variable, so a local run and a CI run differ only there.
    loaded = settings.default
    assert loaded is not None and loaded.derandomize == bool(os.environ.get("CI"))
