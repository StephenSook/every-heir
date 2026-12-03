"""Every rule node a share can be settled under carries its quote, URL, SHA-256 and person check.

A usable rule node is a Rule that is verified and holds a rule (no gap reason), or a verified
SurvivorshipRule. Each one needs at least one quote, every quote needs an https URL and the
SHA-256 of the committed copy it was checked against, and release needs a person check. The
check runs on a fresh graph and on the committed store, which is what the clients open.
"""

from __future__ import annotations

import copy
import hashlib
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT, load_rules

STORE = REPO_ROOT / "data" / "every-heir.rl"
NODES = """
MATCH (r)
WHERE (r:Rule AND r.verified AND r.gap_reason = '') OR (r:SurvivorshipRule AND r.verified)
OPTIONAL MATCH (r)-[:QUOTES|STATED_BY]->(q:Quote)
RETURN r.id AS id, labels(r)[0] AS label, r.person_checked AS person_checked,
       [x IN collect(q) WHERE x IS NOT NULL |
        {id: x.id, url: x.url, sha256: x.sha256, file: x.file}] AS quotes
ORDER BY id
"""
SKIPPED = """
MATCH (r)
WHERE (r:Rule AND NOT (r.verified AND r.gap_reason = '')) OR (r:SurvivorshipRule AND NOT r.verified)
RETURN r.id AS id ORDER BY id
"""
HEX64 = re.compile(r"[0-9a-f]{64}")
# Eras verified by machine whose person check is still to come. None today.
AWAITING_PERSON_CHECK: set[str] = set()


def sha256_of(file: str | None) -> str | None:
    if not file or not (REPO_ROOT / file).is_file():
        return None
    return hashlib.sha256((REPO_ROOT / file).read_bytes()).hexdigest()


def problems(nodes: list[dict[str, Any]]) -> list[str]:
    found = []
    for node in nodes:
        name = f"{node['label']} {node['id']}"
        if not node["quotes"]:
            found.append(f"{name} has no quote")
        if node["id"] in AWAITING_PERSON_CHECK:
            if node["person_checked"] is not False:
                found.append(f"{name} must await a person check")
        elif node["person_checked"] is not True:
            found.append(f"{name} has no person check")
        for q in node["quotes"]:
            if not (q["url"] or "").startswith("https://"):
                found.append(f"{name} quote {q['id']} has no https URL")
            if not HEX64.fullmatch(q["sha256"] or ""):
                found.append(f"{name} quote {q['id']} has no SHA-256")
            elif sha256_of(q["file"]) != q["sha256"]:
                found.append(f"{name} quote {q['id']} does not hash to its committed copy")
    return found


def read(graph: Graph) -> tuple[list[dict[str, Any]], list[str]]:
    nodes = graph.query(NODES)
    skipped = [r["id"] for r in graph.query(SKIPPED)]
    return nodes, skipped


@pytest.fixture(scope="module")
def fresh() -> tuple[list[dict[str, Any]], list[str]]:
    graph = Graph.new(book=load_rules())
    try:
        return read(graph)
    finally:
        graph.close()


def test_every_usable_rule_node_in_a_fresh_graph_passes(
    fresh: tuple[list[dict[str, Any]], list[str]],
) -> None:
    nodes, skipped = fresh
    assert [n["id"] for n in nodes] == [
        "ga-1863-widow-elects",
        "ga-1969-widow-takes",
        "ga-1982-ocga-53-4-2",
        "ga-1985-ocga-53-4-2",
        "ga-ocga-53-10-2",
        "ga-ocga-53-2-1",
        "ga-ocga-53-2-1-2022",
    ]
    # Gap and unverified eras settle nothing, so they are left out, by name.
    assert skipped == ["ga-1968-gap", "ga-before-1863"]
    assert problems(nodes) == []


def test_the_committed_store_passes_the_same_check(
    fresh: tuple[list[dict[str, Any]], list[str]],
) -> None:
    graph = Graph.open(STORE)
    try:
        nodes, skipped = read(graph)
    finally:
        graph.close()
    assert (nodes, skipped) == fresh
    assert problems(nodes) == []


@pytest.mark.parametrize(
    ("plant", "expected"),
    [
        (lambda n: n.update(quotes=[]), "has no quote"),
        (lambda n: n.update(person_checked=False), "has no person check"),
        (lambda n: n.update(person_checked=None), "has no person check"),
        (lambda n: n["quotes"][0].update(url=""), "has no https URL"),
        (lambda n: n["quotes"][0].update(url="http://example.org"), "has no https URL"),
        (lambda n: n["quotes"][0].update(sha256=None), "has no SHA-256"),
        (lambda n: n["quotes"][0].update(sha256="0" * 64), "does not hash to its committed copy"),
        (lambda n: n["quotes"][0].update(file="sources/missing.txt"), "does not hash"),
    ],
)
def test_the_check_finds_each_planted_gap(
    fresh: tuple[list[dict[str, Any]], list[str]], plant: Any, expected: str
) -> None:
    nodes = copy.deepcopy(fresh[0])
    plant(nodes[0])
    found = problems(nodes)
    assert len(found) == 1 and expected in found[0] and nodes[0]["id"] in found[0], found


def test_every_quote_file_is_inside_the_repo(
    fresh: tuple[list[dict[str, Any]], list[str]],
) -> None:
    for node in fresh[0]:
        for q in node["quotes"]:
            path = (REPO_ROOT / q["file"]).resolve()
            assert path.is_relative_to(REPO_ROOT) and path.is_file(), q
            assert Path(q["file"]).parts[0] == "sources", q


def test_a_graph_built_from_a_book_missing_a_person_check_fails() -> None:
    """End to end: the gap reaches the graph's Rule node, and the check names it."""
    book = load_rules()
    eras = tuple(
        replace(e, person_checked=False) if e.id == "ga-1969-widow-takes" else e for e in book.eras
    )
    graph = Graph.new(book=replace(book, eras=eras))
    try:
        nodes, _ = read(graph)
    finally:
        graph.close()
    assert problems(nodes) == ["Rule ga-1969-widow-takes has no person check"]
