"""The CHILD_OF walks follow at most 30 generations. A family deeper than that is refused by
name, so no descendant is ever cut off silently. Test fixtures, not evidence."""

from __future__ import annotations

import re
from datetime import date

import pytest

from everyheir.engine import DESCENT_BOUND, Graph, Refusal, Refused, Settlement
from everyheir.rules import REPO_ROOT

CYPHER = REPO_ROOT / "cypher"


def chain(generations: int) -> Graph:
    """x died in 2000 leaving a living child s and a line c1 to cN: each generation of the line
    predeceased x, and the last one is alive."""
    g = Graph.new(development=True)
    g.add_person("x", "decedent", died=(date(2000, 5, 1), date(2000, 5, 1)))
    g.add_person("s", "living child", alive_on=date(2001, 1, 1))
    g.add_child("s", "x")
    parent = "x"
    for n in range(1, generations + 1):
        last = n == generations
        g.add_person(
            f"c{n}",
            f"generation {n}",
            died=None if last else (date(1990, 1, 1), date(1990, 1, 1)),
            alive_on=date(2001, 1, 1) if last else None,
        )
        g.add_child(f"c{n}", parent)
        parent = f"c{n}"
    return g


def test_the_bound_is_thirty_generations() -> None:
    assert DESCENT_BOUND == 30


def test_a_descendant_thirty_generations_down_inherits() -> None:
    result = chain(30).settle("x")
    assert isinstance(result, Settlement)
    assert sorted((s.heir, s.num, s.den) for s in result.shares) == [("c30", 1, 2), ("s", 1, 2)]


@pytest.mark.parametrize("baseline", [False, True])
def test_a_family_more_than_thirty_generations_deep_is_refused_by_name(baseline: bool) -> None:
    g = chain(31)
    result = g.settle_baseline("x") if baseline else g.settle("x")
    assert isinstance(result, Refusal)
    assert [r.code for r in result.reasons] == ["descent_too_deep"]
    assert "30 generations" in result.reasons[0].message


def test_a_loop_thirty_generations_long_is_still_refused_at_entry() -> None:
    g = chain(30)
    with pytest.raises(Refused, match="cycle"):
        g.add_child("x", "c30")


def test_no_cypher_file_walks_child_of_without_the_bound() -> None:
    walks = []
    for path in sorted(CYPHER.glob("*.cypher")):
        for line in path.read_text(encoding="utf-8").splitlines():
            code = line.split("//", 1)[0]
            for m in re.finditer(r"CHILD_OF\]-?>?([^(\s]*)\(", code):
                walks.append((path.name, m.group(1)))
    quantified = [(name, q) for name, q in walks if q]
    assert {name for name, _ in quantified} == {
        "baseline_descendants.cypher",
        "descendants.cypher",
        "left_out.cypher",
        "guard_add_child.cypher",
        "guard_add_marriage.cypher",
        "loop_path.cypher",
        "married_link_path.cypher",
        "descent_over_bound.cypher",
        "kin_over_bound.cypher",
        "remote_kin.cypher",
    }
    for name, q in quantified:
        if name == "married_link_path.cypher":
            assert q == "{0,30}", (name, q)
        elif name == "remote_kin.cypher":
            assert q in ("{1,30}", "{0,30}"), (name, q)
        elif name == "kin_over_bound.cypher":
            assert q in ("{1,30}", "{1,31}"), (name, q)
        else:
            assert q in ("{1,30}", "{31}"), (name, q)
    assert len(walks) > len(quantified), "the scan saw no single-step CHILD_OF at all"
