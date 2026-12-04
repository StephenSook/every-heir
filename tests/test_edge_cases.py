"""Edge cases on the engine's own ground: role-named families, test fixtures, not evidence.

Settled cases have an answer the statute quotes in rules/georgia.json fix, and each names the
quotes its answer rests on. Refused cases are ones the quotes don't settle (a count that reads
two ways, a date whose rule is disputed, a rule era not read or not entered, facts the engine
doesn't model): the engine must refuse with the named code and never give a fraction.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

import pytest

from everyheir.engine import Graph, Refusal, Settlement
from everyheir.rules import load_rules

LATER = date(2030, 1, 1)


def day(text: str) -> tuple[date, date]:
    one = date.fromisoformat(text)
    return (one, one)


def family(
    died: str, kids: int, *, spouse: bool = True, election: str | None = None, sex: str = "M"
) -> Graph:
    """The decedent x, holding the whole tract, with a living spouse and kids living children."""
    g = Graph.new()
    g.add_person("x", "decedent", died=day(died), sex=sex, spouse_election=election)
    g.add_holding("x", "t", "the tract", 1, 1)
    if spouse:
        g.add_person("s", "spouse", alive_on=LATER, sex="F" if sex == "M" else "M")
        g.add_marriage("x", "s")
    for i in range(1, kids + 1):
        g.add_person(f"c{i}", f"child {i}", alive_on=LATER)
        g.add_child(f"c{i}", "x")
    return g


def two_lines() -> Graph:
    """Two predeceased children's children married; their child descends from x twice."""
    g = Graph.new()
    g.add_person("x", "decedent", died=day("2010-06-01"), sex="M")
    g.add_holding("x", "t", "the tract", 1, 1)
    for pid, died in (("a", "2000-01-01"), ("b", "2001-01-01")):
        g.add_person(pid, f"child {pid}", died=day(died))
        g.add_child(pid, "x")
    for pid, parent, died in (("ga", "a", "2008-01-01"), ("gb", "b", "2009-01-01")):
        g.add_person(pid, f"grandchild {pid}", died=day(died))
        g.add_child(pid, parent)
    g.add_marriage("ga", "gb")
    g.add_person("g", "great-grandchild", alive_on=LATER)
    g.add_child("g", "ga")
    g.add_child("g", "gb")
    return g


def after_born(born: str, died_at: str | None = None) -> Callable[[Graph], None]:
    def add(g: Graph) -> None:
        name = f"after-born child {born}"
        pid = f"p{born}{died_at or ''}"
        if died_at:
            g.add_person(pid, name, born=day(born), died=day(died_at))
        else:
            g.add_person(pid, name, born=day(born), alive_on=LATER)
        g.add_child(pid, "x")

    return add


def with_(g: Graph, *steps: Callable[[Graph], None]) -> Graph:
    for step in steps:
        step(g)
    return g


def all_children_predeceased() -> Graph:
    g = family("2006-11-01", 0, spouse=False)
    for pid, died in (("a", "1999-01-01"), ("b", "2001-01-01")):
        g.add_person(pid, f"child {pid}", died=day(died))
        g.add_child(pid, "x")
    for pid, parent in (("g1", "a"), ("g2", "a"), ("g3", "b")):
        g.add_person(pid, f"grandchild {pid}", alive_on=LATER)
        g.add_child(pid, parent)
    return g


def death_range_across_1968() -> Graph:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1968, 4, 1), date(1968, 4, 15)), sex="M")
    g.add_holding("x", "t", "the tract", 1, 1)
    g.add_person("s", "spouse", alive_on=LATER, sex="F")
    g.add_marriage("x", "s")
    return g


def second_spouse(g: Graph) -> None:
    g.add_person("s2", "spouse 2", alive_on=LATER, sex="F")
    g.add_marriage("x", "s2")


def widow_remarried() -> Graph:
    """The widow of a 1950 death, who elected a child's part, remarries and dies in 1975."""
    g = Graph.new()
    g.add_person("h1", "decedent", died=day("1950-05-01"), sex="M", spouse_election="child_part")
    g.add_person("x", "widow", died=day("1975-08-01"), sex="F")
    g.add_person("h2", "spouse 2", alive_on=LATER, sex="M")
    g.add_marriage("h1", "x")
    g.add_marriage("x", "h2")
    g.add_holding("h1", "t", "the tract", 1, 1)
    for pid, parents in (("a", ("h1", "x")), ("b", ("h1", "x")), ("c", ("x", "h2"))):
        g.add_person(pid, f"child {pid}", alive_on=LATER)
        for parent in parents:
            g.add_child(pid, parent)
    first = g.settle("h1")
    assert isinstance(first, Settlement), first
    return g


@dataclass(frozen=True)
class Settled:
    build: Callable[[], Graph]
    era: str
    quotes: tuple[str, ...]
    shares: dict[str, str]


@dataclass(frozen=True)
class Refuses:
    build: Callable[[], Graph]
    codes: tuple[str, ...]


SETTLED = {
    # 53-2-1: the spouse shares equally with the children, never less than one third.
    "three-children-floor-2004": Settled(
        lambda: family("2004-09-01", 3),
        "ga-ocga-53-2-1",
        ("spouse-and-descendants",),
        {"s": "1/3", "c1": "2/9", "c2": "2/9", "c3": "2/9"},
    ),
    "four-children-floor-2004": Settled(
        lambda: family("2004-09-01", 4),
        "ga-ocga-53-2-1",
        ("spouse-and-descendants",),
        {"s": "1/3", "c1": "1/6", "c2": "1/6", "c3": "1/6", "c4": "1/6"},
    ),
    "first-day-of-53-2-1": Settled(
        lambda: family("1998-01-01", 3),
        "ga-ocga-53-2-1",
        ("spouse-and-descendants", "effective-date"),
        {"s": "1/3", "c1": "2/9", "c2": "2/9", "c3": "2/9"},
    ),
    "last-day-of-release-85": Settled(
        lambda: family("2022-06-30", 1),
        "ga-ocga-53-2-1",
        ("spouse-and-descendants",),
        {"s": "1/2", "c1": "1/2"},
    ),
    # The 1982 Code from November 1, 1982: the widow takes a child's part, never less than one
    # fifth once the shares exceed five.
    "first-day-of-the-1982-code": Settled(
        lambda: family("1982-11-01", 2),
        "ga-1982-ocga-53-4-2",
        ("spouse-and-descendants", "effective-date"),
        {"s": "1/3", "c1": "1/3", "c2": "1/3"},
    ),
    "six-child-lines-1983": Settled(
        lambda: family("1983-06-01", 6),
        "ga-1982-ocga-53-4-2",
        ("five-shares", "one-fifth"),
        {"s": "1/5", **{f"c{i}": "2/15" for i in range(1, 7)}},
    ),
    # Act 685 from July 1, 1985: either spouse takes a child's part, never less than one fourth
    # once the shares exceed four.
    "first-day-of-the-1985-act": Settled(
        lambda: family("1985-07-01", 2),
        "ga-1985-ocga-53-4-2",
        ("spouse-and-descendants", "effective-date"),
        {"s": "1/3", "c1": "1/3", "c2": "1/3"},
    ),
    "five-child-lines-1990": Settled(
        lambda: family("1990-08-01", 5),
        "ga-1985-ocga-53-4-2",
        ("spouse-and-descendants",),
        {"s": "1/4", **{f"c{i}": "3/20" for i in range(1, 6)}},
    ),
    "last-day-before-53-2-1": Settled(
        lambda: family("1997-12-31", 3),
        "ga-1985-ocga-53-4-2",
        ("spouse-and-descendants",),
        {"s": "1/4", "c1": "1/4", "c2": "1/4", "c3": "1/4"},
    ),
    # Release 86 carries 53-2-1 on from July 1, 2022: the spouse shares equally with one child.
    "first-day-after-release-85": Settled(
        lambda: family("2022-07-01", 1),
        "ga-ocga-53-2-1-2022",
        ("spouse-and-descendants",),
        {"s": "1/2", "c1": "1/2"},
    ),
    "last-day-of-2026": Settled(
        lambda: family("2026-12-31", 3),
        "ga-ocga-53-2-1-2022",
        ("spouse-and-descendants",),
        {"s": "1/3", "c1": "2/9", "c2": "2/9", "c3": "2/9"},
    ),
    # From July 1, 1969 the widow takes a child's part with no election.
    "first-day-widow-takes": Settled(
        lambda: family("1969-07-01", 2),
        "ga-1969-widow-takes",
        ("spouse-and-descendants", "seymour-date"),
        {"s": "1/3", "c1": "1/3", "c2": "1/3"},
    ),
    # The Code of 1863 took effect January 1, 1863: a widow who elected a child's part.
    "first-day-of-the-1863-code": Settled(
        lambda: family("1863-01-01", 1, election="child_part"),
        "ga-1863-widow-elects",
        ("spouse-and-descendants",),
        {"s": "1/2", "c1": "1/2"},
    ),
    "widow-elects-child-part-1940": Settled(
        lambda: family("1940-03-01", 3, election="child_part"),
        "ga-1863-widow-elects",
        ("spouse-and-descendants-1933",),
        {"s": "1/4", "c1": "1/4", "c2": "1/4", "c3": "1/4"},
    ),
    # Dower gives the widow no part of the fee: the children take it.
    "widow-elects-dower-1940": Settled(
        lambda: family("1940-03-01", 3, election="dower"),
        "ga-1863-widow-elects",
        ("spouse-and-descendants-1933",),
        {"c1": "1/3", "c2": "1/3", "c3": "1/3"},
    ),
    # Six child lines: the shares exceed five under either count, so the widow takes 1/5.
    "six-children-widow-one-fifth-1955": Settled(
        lambda: family("1955-09-01", 6, election="child_part"),
        "ga-1863-widow-elects",
        ("spouse-and-descendants-1933",),
        {"s": "1/5", **{f"c{i}": "2/15" for i in range(1, 7)}},
    ),
}

REFUSED = {
    # No quote says what one heir takes through two lines; the engine doesn't pick.
    "one-heir-through-two-lines": Refuses(two_lines, ("two_lines_of_descent",)),
    # Whether the ten-month anniversary day itself is "within ten months" is not settled, so a
    # birth on it is refused (Nov 30 is the anniversary of Jan 31, the month being shorter).
    "after-born-at-ten-months": Refuses(
        lambda: with_(family("2000-01-31", 1), after_born("2000-11-30")), ("posthumous_child",)
    ),
    # The twin alive later counts under O.C.G.A. 53-2-1(b)(1). The twin who died within four
    # days isn't shown to have lived 120 hours, so the death is refused.
    "after-born-twins": Refuses(
        lambda: with_(
            family("2001-01-15", 1),
            after_born("2001-03-01", "2001-03-05"),
            after_born("2001-03-01"),
        ),
        ("posthumous_child",),
    ),
    "born-a-year-after-the-death": Refuses(
        lambda: with_(family("2012-06-01", 0), after_born("2013-06-01")), ("posthumous_child",)
    ),
    # "Exceed five": whether the widow's own share is counted is open.
    "five-child-lines-1950": Refuses(
        lambda: family("1950-08-01", 5, election="child_part"), ("shares_count_unsettled",)
    ),
    "approval-day-of-the-1968-act": Refuses(
        lambda: family("1968-04-08", 2), ("rule_date_disputed",)
    ),
    "after-dower-ended-before-july-1969": Refuses(
        lambda: family("1969-05-01", 2), ("rule_date_disputed",)
    ),
    "day-before-the-1863-code": Refuses(
        lambda: family("1862-12-31", 1, election="child_part"), ("unverified_era",)
    ),
    # "Unless the shares exceed four in number": with four child lines it isn't read whether the
    # widow's own share counts, so the count is refused.
    "four-child-lines-1990": Refuses(lambda: family("1990-08-01", 4), ("shares_count_unsettled",)),
    # Nothing covers deaths from 2027 yet.
    "first-day-of-2027": Refuses(lambda: family("2027-01-01", 1), ("no_era",)),
    # "The nearest degree in which there is any survivor": with no child alive, which degree
    # the grandchildren stand in is not settled by a read case.
    "every-child-predeceased-2006": Refuses(
        all_children_predeceased, ("all_children_predeceased",)
    ),
    "widow-election-unknown-1940": Refuses(lambda: family("1940-03-01", 3), ("election_unknown",)),
    "death-range-across-april-8-1968": Refuses(death_range_across_1968, ("era_span",)),
    "two-surviving-spouses-2002": Refuses(
        lambda: with_(family("2002-05-01", 2), second_spouse), ("two_spouses",)
    ),
    # The 1896 and 1975 rules cover widows. A surviving husband is refused.
    "widow-remarried-dies-1975": Refuses(widow_remarried, ("spouse_not_covered",)),
    "wife-dies-1896-husband-survives": Refuses(
        lambda: family("1896-05-01", 2, sex="F"), ("spouse_not_covered", "election_unknown")
    ),
    "no-spouse-no-descendants-2001": Refuses(
        lambda: family("2001-07-01", 0, spouse=False), ("no_heirs_in_scope",)
    ),
}


def shares(result: Settlement) -> dict[str, str]:
    return {s.heir: f"{s.num}/{s.den}" for s in result.shares}


def owners(g: Graph, on: str) -> dict[str, str]:
    held = g.holdings("t", date.fromisoformat(on))
    return {h.owner: f"{h.num}/{h.den}" for h in held.owners}


@pytest.mark.parametrize("name", SETTLED)
def test_a_settled_case_gives_the_quoted_answer(name: str) -> None:
    case = SETTLED[name]
    era = load_rules().era(case.era)
    assert era.verified and era.person_checked
    assert set(case.quotes) <= {q.id for q in era.quotes}
    assert sum(Fraction(v) for v in case.shares.values()) == 1
    result = case.build().settle("x")
    assert isinstance(result, Settlement), result
    assert result.era_id == case.era
    assert shares(result) == case.shares


@pytest.mark.parametrize("name", REFUSED)
def test_a_refused_case_is_refused_with_its_code(name: str) -> None:
    result = REFUSED[name].build().settle("x")
    assert isinstance(result, Refusal), result
    assert tuple(r.code for r in result.reasons) == REFUSED[name].codes


def test_simultaneous_deaths_pass_each_estate_as_if_its_owner_survived() -> None:
    """53-10-2: no evidence which spouse died first, so the husband's land skips his wife."""
    g = Graph.new()
    g.add_person("x", "decedent", died=day("2004-06-12"), sex="M")
    g.add_person("w", "spouse", died=day("2004-06-12"), sex="F")
    g.add_marriage("x", "w")
    g.add_holding("x", "t", "the tract", 1, 1)
    for pid in ("c1", "c2"):
        g.add_person(pid, f"child {pid}", alive_on=LATER)
        g.add_child(pid, "x")
        g.add_child(pid, "w")
    before = g.settle("x")
    assert isinstance(before, Refusal), before
    assert [r.code for r in before.reasons] == ["survivorship_unclear"]
    g.add_simultaneous_death("x", "w")
    result = g.settle("x")
    assert isinstance(result, Settlement), result
    assert {s.quote.id for s in load_rules().survivorship} == {"simultaneous-death"}
    assert shares(result) == {"c1": "1/2", "c2": "1/2"}
    assert owners(g, "2005-01-01") == {"c1": "1/2", "c2": "1/2"}


def test_a_spouse_who_dies_a_day_later_survives_and_her_share_moves_on() -> None:
    """No margin applies between two deaths: the 120-hour clause is about after-born children."""
    g = Graph.new()
    g.add_person("x", "decedent", died=day("2003-05-01"), sex="M")
    g.add_person("w", "spouse", died=day("2003-05-02"), sex="F")
    g.add_marriage("x", "w")
    g.add_holding("x", "t", "the tract", 1, 1)
    for pid in ("c1", "c2"):
        g.add_person(pid, f"child {pid}", alive_on=LATER)
        g.add_child(pid, "x")
        g.add_child(pid, "w")
    first = g.settle("x")
    assert isinstance(first, Settlement), first
    assert shares(first) == {"w": "1/3", "c1": "1/3", "c2": "1/3"}
    second = g.settle("w")
    assert isinstance(second, Settlement), second
    assert shares(second) == {"c1": "1/2", "c2": "1/2"}
    assert owners(g, "2003-04-30") == {"x": "1/1"}
    assert owners(g, "2003-05-01") == {"w": "1/3", "c1": "1/3", "c2": "1/3"}
    assert owners(g, "2004-01-01") == {"c1": "1/2", "c2": "1/2"}


def test_a_child_who_dies_after_the_parent_takes_and_passes_the_share_on() -> None:
    """Title vests at the death: a child alive that day takes, whatever happens to them next."""
    g = Graph.new()
    g.add_person("x", "decedent", died=day("2001-03-01"), sex="M")
    g.add_holding("x", "t", "the tract", 1, 1)
    g.add_person("c1", "child 1", died=day("2001-04-15"))
    g.add_person("c2", "child 2", alive_on=LATER)
    g.add_person("g", "grandchild", alive_on=LATER)
    g.add_child("c1", "x")
    g.add_child("c2", "x")
    g.add_child("g", "c1")
    first = g.settle("x")
    assert isinstance(first, Settlement), first
    assert shares(first) == {"c1": "1/2", "c2": "1/2"}
    second = g.settle("c1")
    assert isinstance(second, Settlement), second
    assert shares(second) == {"g": "1/1"}
    assert owners(g, "2003-01-01") == {"c2": "1/2", "g": "1/2"}
