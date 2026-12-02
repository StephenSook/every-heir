"""data/rules-only.rl: the store a client starts its own family from.

It holds the ontology and every rule, survivorship rule and quote node, and no family. A client
copies it, opens the copy for writing, and enters a family one call at a time.
vectors/from-empty.json pins that path step by step, including a refused step; it is a test
fixture, not evidence.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
import relate

from everyheir import fromempty, store
from everyheir.engine import Graph, Refused
from everyheir.rules import REPO_ROOT, load_rules

RULES_ONLY = REPO_ROOT / "data" / "rules-only.rl"
VECTOR = REPO_ROOT / "vectors" / "from-empty.json"


def read(path: Path, cypher: str) -> list[dict[str, Any]]:
    db = relate.Database(str(path), read_only=True)
    try:
        rows: list[dict[str, Any]] = db.execute(cypher).data
    finally:
        db.close()
    return rows


def test_the_store_holds_every_rule_and_no_family() -> None:
    labels = Counter(r["l"] for r in read(RULES_ONLY, "MATCH (n) RETURN labels(n)[0] AS l"))
    book = load_rules()
    quotes = {q.id for e in book.eras for q in e.quotes} | {s.quote.id for s in book.survivorship}
    assert labels["Rule"] == len(book.eras)
    assert labels["SurvivorshipRule"] == len(book.survivorship)
    assert labels["Quote"] == sum(len(e.quotes) for e in book.eras) + len(book.survivorship)
    assert set(labels) == {"Rule", "SurvivorshipRule", "Quote"}, labels
    assert quotes
    fresh = Graph.new(book=book)
    try:
        made = fresh.query("SHOW CONSTRAINTS YIELD name RETURN count(*) AS n")[0]["n"]
    finally:
        fresh.close()
    assert len(store.constraints(RULES_ONLY)) == made > 0


def test_the_committed_store_is_current() -> None:
    assert store.rules_only_problems(RULES_ONLY, load_rules()) == []


def test_a_store_built_under_an_older_ontology_is_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from everyheir import cypher

    full = cypher.ONTOLOGY.read_text(encoding="utf-8")
    trimmed = tmp_path / "older.yaml"
    trimmed.write_text(
        "".join(line for line in full.splitlines(keepends=True) if "reading_text:" not in line),
        encoding="utf-8",
    )
    built = tmp_path / "rules-only.rl"
    with monkeypatch.context() as m:
        m.setattr("everyheir.engine.ONTOLOGY", trimmed)
        store.build_rules_only(load_rules(), built)
    assert store.rules_only_problems(built, load_rules()) == [
        "data/rules-only.rl holds other constraints than a rebuild",
        "data/rules-only.rl holds another ontology than a rebuild",
    ]
    assert store.rules_only_problems(tmp_path / "missing.rl", load_rules()) == [
        "data/rules-only.rl is missing"
    ]


def test_the_manifest_pins_the_store() -> None:
    lines: dict[str, str] = {}
    for line in store.MANIFEST.read_text(encoding="utf-8").splitlines():
        digest, path = line.split("  ", 1)
        lines[path] = digest
    assert lines["data/rules-only.rl"] == hashlib.sha256(RULES_ONLY.read_bytes()).hexdigest()
    # The build writes that line too, so a rebuild keeps pinning the store.
    assert store.MANIFEST.read_text(encoding="utf-8") == store.render_manifest()


def test_open_is_read_only_unless_writing_is_asked_for(tmp_path: Path) -> None:
    copy = tmp_path / "mine.rl"
    shutil.copy(RULES_ONLY, copy)
    before = hashlib.sha256(copy.read_bytes()).hexdigest()
    graph = Graph.open(copy)
    try:
        with pytest.raises(Exception, match="read-only"):
            graph.add_person("x", "decedent")
    finally:
        graph.close()
    assert hashlib.sha256(copy.read_bytes()).hexdigest() == before
    graph = Graph.open(copy, writable=True)
    try:
        graph.add_person("x", "decedent")
        assert graph.query("MATCH (p:Person) RETURN count(p) AS n")[0]["n"] == 1
    finally:
        graph.close()


def test_the_vector_is_labelled_and_role_named() -> None:
    doc = json.loads(VECTOR.read_text(encoding="utf-8"))
    assert doc["label"] == "test fixture, not evidence"
    assert doc["store"] == "data/rules-only.rl"
    names = [s["args"]["name"] for s in doc["steps"] if s["call"] == "add_person"]
    assert names and all(n.split(" ")[0] in fromempty.ROLES for n in names), names
    calls = [s["call"] for s in doc["steps"]]
    assert {"add_person", "add_child", "add_marriage", "add_holding", "settle", "holdings"} <= set(
        calls
    )
    refused = [s for s in doc["steps"] if "refused" in s["expect"]]
    assert [s["expect"]["refused"] for s in refused] == [
        "bad_value",
        "unknown_person",
        "married_in_line",
    ]
    assert all(s["expect"]["unchanged"] for s in refused)
    # The first refused holding's denominator is past what a 64-bit integer holds.
    assert refused[0]["args"]["den"] == 2**63


def test_the_vector_replays_on_a_copy_of_the_committed_store(tmp_path: Path) -> None:
    doc = json.loads(VECTOR.read_text(encoding="utf-8"))
    copy = tmp_path / "mine.rl"
    shutil.copy(RULES_ONLY, copy)
    graph = Graph.open(copy, writable=True)
    try:
        got = fromempty.replay(graph, doc["steps"])
    finally:
        graph.close()
    assert got == [s["expect"] for s in doc["steps"]]


def test_the_committed_vector_equals_a_fresh_build() -> None:
    assert VECTOR.read_text(encoding="utf-8") == fromempty.render(load_rules())


def engine_calls() -> dict[str, tuple[set[str], set[str]]]:
    """Each Graph method's Cypher files and Refused codes, following its calls to self, read
    from engine.py itself."""
    source = (REPO_ROOT / "src" / "everyheir" / "engine.py").read_text(encoding="utf-8")
    graph = next(
        n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "Graph"
    )
    methods = {f.name: f for f in graph.body if isinstance(f, ast.FunctionDef)}

    def walk(name: str, seen: set[str]) -> tuple[set[str], set[str]]:
        if name in seen or name not in methods:
            return set(), set()
        seen.add(name)
        files: set[str] = set()
        codes: set[str] = set()
        for node in ast.walk(methods[name]):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            called = getattr(fn, "id", getattr(fn, "attr", ""))
            first = node.args[0] if node.args else None
            literal = first.value if isinstance(first, ast.Constant) else None
            if called == "query" and isinstance(literal, str):
                files.add(f"{literal}.cypher")
            if called == "Refused" and isinstance(literal, str):
                codes.add(literal)
            if isinstance(fn, ast.Attribute) and getattr(fn.value, "id", "") == "self":
                more = walk(fn.attr, seen)
                files |= more[0]
                codes |= more[1]
        return files, codes

    return {name: walk(name, set()) for name in methods}


def test_the_call_order_table_matches_the_engine() -> None:
    page = (REPO_ROOT / "docs" / "family-format.md").read_text(encoding="utf-8")
    table = page.split("### Call order", 1)[1]
    rows = [line for line in table.splitlines() if re.match(r"\| \d+ \|", line)]
    assert [r.split("|")[1].strip() for r in rows] == [str(n) for n in range(1, 8)]
    found = engine_calls()
    for row in rows:
        cells = [c.strip() for c in row.split("|")[1:-1]]
        call = re.findall(r"`([a-z_]+)`", cells[1])[0]
        files, codes = found[call]
        if call == "settle":
            continue
        assert set(re.findall(r"`([a-z_]+\.cypher)`", cells[2])) == files - {
            "settled_count.cypher"
        }, call
        assert set(re.findall(r"`([a-z_]+)`", cells[3])) == codes, call
    assert "`settled_count.cypher`" in table and "`facts_frozen`" in table


def test_a_refused_call_that_wrote_is_recorded_as_changed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The replay's state check can fail: a call that writes and then refuses is caught."""

    def writes_then_refuses(self: Graph, a: str, b: str) -> None:
        self.add_person("stray", "child stray")
        raise Refused("married_in_line", f"{a!r} and {b!r}")

    graph = Graph.new()
    try:
        graph.add_person("x", "decedent")
        graph.add_person("s", "spouse")
        monkeypatch.setattr(Graph, "add_marriage", writes_then_refuses)
        got = fromempty.replay(graph, [{"call": "add_marriage", "args": {"a": "x", "b": "s"}}])
    finally:
        graph.close()
    assert got == [{"refused": "married_in_line", "unchanged": False}]
