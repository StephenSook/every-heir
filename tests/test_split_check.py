"""The published property run (scripts/split_check.py, results/split-check.json): its record is
current for this engine and walk, its counts are the walk's own, and the first families of the
same seed settle through the graph exactly as the walk says on every test run."""

from __future__ import annotations

import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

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


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"matched": -1}, "its matched count isn't a count of its families"),
        ({"matched": True}, "its matched count isn't a count of its families"),
        ({"shares": -1}, "its settled, shares and refused aren't the walk's own counts"),
        ({"relate_version": "0.0.0"}, "it was written with another Relate version"),
        ({"rules_sha256": "0" * 64}, "rules/georgia.json changed since it was written"),
    ],
)
def test_a_record_that_cant_be_true_or_outgrew_its_inputs_is_refused(
    change: dict[str, object], said: str
) -> None:
    assert said in split_check.record_problems({**RECORD, **change}, REPO_ROOT)


def test_a_name_given_twice_is_not_a_match() -> None:
    """A dict would keep the last of two shares for one heir and hide the first."""
    assert split_check._once([("a", Fraction(1, 2)), ("a", Fraction(1))]) is None
    assert split_check._once([("a", Fraction(1, 2)), ("b", Fraction(1, 2))]) == {
        "a": Fraction(1, 2),
        "b": Fraction(1, 2),
    }


def test_owners_read_back_from_the_graph_must_match_too(monkeypatch: pytest.MonkeyPatch) -> None:
    """The right shares from settle aren't enough: holdings.cypher must read the same owners
    from what the graph stored."""
    spouse, children = next(
        (s, c) for s, c in split_check.families() if s and any(map(split_check.is_live, c))
    )
    g = Graph.new()
    try:
        x = split_check.enter_family(g, spouse, children)
        real = g.holdings

        def moved(tract: str, as_of: object) -> object:
            held = real(tract, as_of)  # type: ignore[arg-type]
            first, *rest = held.owners
            return replace(held, owners=(replace(first, owner="someone-else"), *rest))

        monkeypatch.setattr(g, "holdings", moved)
        assert split_check.settled_as_walked(g, x, spouse, children) is False
    finally:
        g.close()


def test_a_changed_source_file_changes_the_sources_digest(tmp_path: Path) -> None:
    """A rule is used only while its quotes are in the source files, so the record pins them."""
    from everyheir.quotes import manifest_files

    root = tmp_path
    files = ["sources/manifest.json", *sorted(manifest_files(REPO_ROOT))]
    for name in files:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes((REPO_ROOT / name).read_bytes())
    before = split_check.sources_sha256(root)
    assert before == split_check.sources_sha256(REPO_ROOT) == RECORD["sources_sha256"]
    target = root / files[1]
    target.write_bytes(target.read_bytes() + b"\n")
    assert split_check.sources_sha256(root) != before
