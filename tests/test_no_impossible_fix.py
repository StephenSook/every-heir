"""No refused death asks for a fact its rule era can't use. Under a widow-only rule a husband has
no election, so where the spouse isn't covered (spouse_not_covered) the election's sentence and
fix say no election applies, instead of asking for one (Jones v. Alexander's 1950 death).

Every committed export and vector that carries a death's codes and fixes is walked."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from everyheir.rules import REPO_ROOT
from everyheir.to_settle import IF_WIDOW_FIX, NO_ELECTION_FIX

ASKS = "election if the record states it"
# A husband's fix says no election applies, and an unrecorded sex's asks only if the record shows
# a widow, so neither asks for an election the rule can't use.
# The court's answer file holds figures, never codes or fixes, and is never opened.
SKIP = {"families/held-out-answers.json"}


def files() -> list[Path]:
    found = sorted((REPO_ROOT / "data" / "export").glob("*.json"))
    found += sorted((REPO_ROOT / "vectors").glob("*.json"))
    found += sorted((REPO_ROOT / "ios" / "EveryHeirCore" / "Tests" / "Vectors").glob("*.json"))
    return [p for p in found if p.relative_to(REPO_ROOT).as_posix() not in SKIP]


def refused(node: Any) -> Iterator[dict[str, Any]]:
    """Every object with a death's codes and its fixes, index for index."""
    if isinstance(node, dict):
        codes, fixes = node.get("codes"), node.get("fixes")
        if isinstance(codes, list) and isinstance(fixes, list) and len(codes) == len(fixes):
            yield node
        for value in node.values():
            yield from refused(value)
    elif isinstance(node, list):
        for value in node:
            yield from refused(value)


def walk() -> list[tuple[str, dict[str, Any]]]:
    return [
        (path.name, death)
        for path in files()
        for death in refused(json.loads(path.read_text(encoding="utf-8")))
    ]


def test_the_walk_reaches_refused_deaths_and_the_jones_stop() -> None:
    deaths = walk()
    assert len(deaths) > 100, "the walk must reach the refused deaths"
    uncovered = [d for _, d in deaths if "spouse_not_covered" in d["codes"]]
    assert any("election_unknown" in d["codes"] for d in uncovered)


def test_no_fix_asks_for_an_election_the_era_gives_no_one() -> None:
    wrong = [
        (name, death["codes"], death["fixes"])
        for name, death in walk()
        if "spouse_not_covered" in death["codes"] and any(ASKS in fix for fix in death["fixes"])
    ]
    assert wrong == []


def test_where_no_election_applies_the_fix_and_sentence_say_so() -> None:
    for name, death in walk():
        if not {"spouse_not_covered", "election_unknown"} <= set(death["codes"]):
            continue
        at = death["codes"].index("election_unknown")
        assert death["fixes"][at] in (NO_ELECTION_FIX, IF_WIDOW_FIX), name
        if "messages" in death:
            assert "took dower" not in death["messages"][at], name
            assert "only a widow chooses dower or a child's part" in death["messages"][at], name


def test_a_covered_widow_is_still_asked_for_her_election() -> None:
    asked = [
        death
        for _, death in walk()
        if "election_unknown" in death["codes"] and "spouse_not_covered" not in death["codes"]
    ]
    assert asked
    for death in asked:
        assert any(ASKS in fix for fix in death["fixes"])
