"""The widow's election, exercised on a stand-in era.

No era before 1998 is verified yet, so the election logic cannot be reached through
rules/georgia.json. These tests build one stand-in era in memory (never written to rules/) to
check that logic: an unknown election must refuse, never default to the child's part. That
default was a defect in the prototype.
"""

from __future__ import annotations

from datetime import date
from fractions import Fraction

from everyheir.engine import Graph, Refusal, Settlement
from everyheir.rules import RuleBook, RuleEra, SpouseRule

STAND_IN = RuleEra(
    id="stand-in-election",
    title="Stand-in era for testing the election logic",
    start=date(1900, 1, 1),
    end=date(1950, 1, 1),
    note="",
    spouse=SpouseRule(
        mode="child_part_if_elected",
        floor_num=1,
        floor_den=5,
        requires_election=True,
        applies_to="widow",
    ),
    descendants="per_stirpes",
    quotes=(),
    verified=True,
    person_checked=True,
)
BOOK = RuleBook(eras=(STAND_IN,), sha256="stand-in")
DIED = (date(1920, 3, 1), date(1920, 3, 1))
ALIVE = date(1925, 1, 1)


def widow_family(children: int, election: str | None, spouse_sex: str | None = "F") -> Graph:
    g = Graph.new(book=BOOK)
    g.add_person("x", "decedent", died=DIED, sex="M", spouse_election=election)
    g.add_person("s", "spouse", alive_on=ALIVE, sex=spouse_sex)
    g.add_marriage("x", "s")
    for i in range(1, children + 1):
        g.add_person(f"c{i}", f"child {i}", alive_on=ALIVE)
        g.add_child(f"c{i}", "x")
    return g


def codes(result: Settlement | Refusal) -> set[str]:
    assert isinstance(result, Refusal), result
    return {r.code for r in result.reasons}


def test_an_unknown_election_refuses_instead_of_assuming_the_childs_part() -> None:
    assert codes(widow_family(3, election=None).settle("x")) == {"election_unknown"}


def test_dower_is_refused_because_fee_shares_are_not_modeled() -> None:
    assert codes(widow_family(3, election="dower").settle("x")) == {"dower_elected"}


def test_childs_part_with_three_children_is_one_quarter() -> None:
    result = widow_family(3, election="child_part").settle("x")
    assert isinstance(result, Settlement)
    assert {s.heir: Fraction(s.num, s.den) for s in result.shares} == {
        "s": Fraction(1, 4),
        "c1": Fraction(1, 4),
        "c2": Fraction(1, 4),
        "c3": Fraction(1, 4),
    }


def test_childs_part_with_six_children_hits_the_one_fifth_floor() -> None:
    result = widow_family(6, election="child_part").settle("x")
    assert isinstance(result, Settlement)
    got = {s.heir: Fraction(s.num, s.den) for s in result.shares}
    assert got["s"] == Fraction(1, 5)
    assert all(got[f"c{i}"] == Fraction(2, 15) for i in range(1, 7))


def test_a_widower_is_refused_where_the_rule_covers_widows_only() -> None:
    result = widow_family(2, election="child_part", spouse_sex="M").settle("x")
    assert codes(result) == {"spouse_not_covered"}


def test_a_spouse_of_unrecorded_sex_is_refused_where_the_rule_covers_widows_only() -> None:
    result = widow_family(2, election="child_part", spouse_sex=None).settle("x")
    assert codes(result) == {"spouse_not_covered"}
