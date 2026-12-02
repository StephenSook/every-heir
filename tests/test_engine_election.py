"""The widow's election, exercised on a stand-in era.

These tests build stand-in eras in memory (never written to rules/) so the election logic is
tested apart from any one era's wording: an unknown election must refuse, never default to the
child's part (that default was a defect in the prototype); a widow shown to have taken dower,
or shown to have made no election, has no share of the fee; an exactly-five-lines count
refuses while the statute's share count is unsettled; and a gap era refuses by name.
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
        unsettled_line_counts=(5,),
    ),
    descendants="per_stirpes",
    quotes=(),
    verified=True,
    person_checked=True,
)
GAP = RuleEra(
    id="stand-in-gap",
    title="Stand-in gap era",
    start=date(1950, 1, 1),
    end=date(1951, 1, 1),
    note="",
    spouse=None,
    descendants=None,
    quotes=(),
    verified=False,
    gap_code="rule_date_disputed",
    gap_reason="two sources disagree on when the rule changed",
)
BOOK = RuleBook(eras=(STAND_IN, GAP), sha256="stand-in")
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


def shares(result: Settlement | Refusal) -> dict[str, Fraction]:
    assert isinstance(result, Settlement), result
    return {s.heir: Fraction(s.num, s.den) for s in result.shares}


def test_a_widow_who_took_dower_has_no_share_of_the_fee() -> None:
    result = widow_family(3, election="dower").settle("x")
    assert shares(result) == {f"c{i}": Fraction(1, 3) for i in range(1, 4)}
    assert isinstance(result, Settlement)
    assert any("dower" in a for a in result.assumptions)


def test_a_widow_shown_to_have_made_no_election_has_no_share_of_the_fee() -> None:
    result = widow_family(8, election="none").settle("x")
    assert shares(result) == {f"c{i}": Fraction(1, 8) for i in range(1, 9)}
    assert isinstance(result, Settlement)
    assert any("no election" in a for a in result.assumptions)


def test_exactly_five_lines_is_refused_while_the_share_count_is_unsettled() -> None:
    assert codes(widow_family(5, election="child_part").settle("x")) == {"shares_count_unsettled"}


def test_exactly_five_lines_settles_when_the_widow_takes_no_share() -> None:
    result = widow_family(5, election="dower").settle("x")
    assert shares(result) == {f"c{i}": Fraction(1, 5) for i in range(1, 6)}


def test_a_death_in_a_gap_era_is_refused_by_name() -> None:
    g = Graph.new(book=BOOK)
    g.add_person("x", "decedent", died=(date(1950, 6, 1), date(1950, 6, 1)))
    g.add_person("c1", "child 1", alive_on=date(1955, 1, 1))
    g.add_child("c1", "x")
    result = g.settle("x")
    assert codes(result) == {"rule_date_disputed"}
    assert isinstance(result, Refusal)
    assert "two sources disagree" in result.reasons[0].message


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
