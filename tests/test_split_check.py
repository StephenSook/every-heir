"""The published property run (scripts/split_check.py, results/split-check.json): its record is
current for this engine and walk, its counts are the walk's own, and the first families of the
same seed settle through the graph exactly as the walk says on every test run."""

from __future__ import annotations

import json
from fractions import Fraction

import pytest

from everyheir import split_check
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT

RECORD = json.loads((REPO_ROOT / split_check.RECORD).read_text(encoding="utf-8"))


def test_the_record_is_current_and_every_family_matched() -> None:
    assert split_check.record_problems(RECORD, REPO_ROOT) == []
    assert RECORD["families"] == split_check.COUNT == 1000
    assert RECORD["matched"] == RECORD["families"]
    assert RECORD["line"] == split_check.line(RECORD["matched"], RECORD["families"])


def test_the_records_counts_are_the_walks_own() -> None:
    """Worked out again here from the seed alone, without the graph."""
    assert split_check.outcomes() == {k: RECORD[k] for k in ("settled", "shares", "refused")}
    # The run isn't all refusals: most families settle, many through a grandchild or deeper.
    assert RECORD["settled"] > 900 and RECORD["shares"] > 10_000


def test_the_first_families_of_the_seed_settle_as_the_walk_says() -> None:
    assert split_check.run(first=30) == (30, 30)


def test_a_wrong_walk_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    """The comparison can fail: a walk that gives the spouse one share too little disagrees."""
    spouse, children = next(
        (s, c) for s, c in split_check.families() if s and any(map(split_check.is_live, c))
    )
    real = split_check.expected

    def off(spouse: bool, children: list[split_check.Node], tag: str = "") -> object:
        want = real(spouse, children, tag)
        assert isinstance(want, dict)
        return {**want, f"{tag}s": want[f"{tag}s"] - Fraction(1, 1000)}

    monkeypatch.setattr(split_check, "expected", off)
    g = Graph.new()
    try:
        x = split_check.enter_family(g, spouse, children)
        assert split_check.settled_as_walked(g, x, spouse, children) is False
    finally:
        g.close()
