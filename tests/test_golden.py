"""The golden table: small role-named families worked by hand from the statute text.

tests/golden/families.json is labelled "test fixtures, not evidence". Each family names the era
it falls in, the quotes its working rests on, the working in words, and the shares (or the
refusal) it gives. The engine must give exactly the same, under exactly that era.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from fractions import Fraction
from typing import Any

import pytest

from everyheir.engine import Graph, Refusal, Settlement
from everyheir.rules import REPO_ROOT, load_rules

TABLE = json.loads((REPO_ROOT / "tests" / "golden" / "families.json").read_text(encoding="utf-8"))
FAMILIES = TABLE["families"]


def build(family: dict[str, Any]) -> Graph:
    died = date.fromisoformat(family["died"])
    later = died + timedelta(days=5 * 365)
    graph = Graph.new()
    for person in family["people"]:
        if person["id"] == "x":
            graph.add_person("x", person["role"], died=(died, died), sex=person.get("sex"))
        elif "died" in person:
            first = date.fromisoformat(person["died"])
            graph.add_person(person["id"], person["role"], died=(first, first))
        else:
            graph.add_person(person["id"], person["role"], alive_on=later, sex=person.get("sex"))
    for a, b in family["marriages"]:
        graph.add_marriage(a, b)
    for child, parent in family["children"]:
        graph.add_child(child, parent)
    return graph


def test_the_table_is_labelled_and_holds_five_to_eight_families() -> None:
    assert TABLE["label"] == "test fixtures, not evidence"
    assert 5 <= len(FAMILIES) <= 8
    assert len({f["id"] for f in FAMILIES}) == len(FAMILIES)
    # Role names only: nobody in the table has a personal name.
    roles = {p["role"] for f in FAMILIES for p in f["people"]}
    assert all(
        r.split(" ")[0] in {"decedent", "spouse", "widow", "child", "grandchild"} for r in roles
    )


@pytest.mark.parametrize("family", FAMILIES, ids=lambda f: f["id"])
def test_each_family_cites_rule_quotes_of_its_own_era(family: dict[str, Any]) -> None:
    era = load_rules().era(family["era"])
    assert era.verified and era.person_checked
    mine = {q.id for q in era.quotes}
    assert family["quotes"] and set(family["quotes"]) <= mine, family["quotes"]
    assert family["working"].strip()


@pytest.mark.parametrize("family", FAMILIES, ids=lambda f: f["id"])
def test_the_engine_gives_the_hand_worked_answer(family: dict[str, Any]) -> None:
    graph = build(family)
    try:
        result = graph.settle("x")
    finally:
        graph.close()
    if "refused" in family:
        assert isinstance(result, Refusal), result
        assert [r.code for r in result.reasons] == [family["refused"]]
        return
    assert isinstance(result, Settlement), result
    assert result.era_id == family["era"]
    got = {s.heir: Fraction(s.num, s.den) for s in result.shares}
    assert got == {k: Fraction(v) for k, v in family["expected"].items()}
    assert sum(got.values()) == 1


def test_the_hand_worked_shares_each_sum_to_one() -> None:
    """A check on the table itself, with no engine: a typo in a fraction fails here first."""
    for family in FAMILIES:
        if "expected" in family:
            assert sum(Fraction(v) for v in family["expected"].values()) == 1, family["id"]
