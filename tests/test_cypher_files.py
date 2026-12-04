"""Every client runs the same Cypher: each file under cypher/ is called by name from the
engine, each name the engine calls has a file, and the engine sends no Cypher of its own."""

from __future__ import annotations

import ast
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

import relate

from everyheir import engine, export
from everyheir.cypher import PREVIEW, query
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT, load_rules

SRC = REPO_ROOT / "src" / "everyheir"
FILES = {p.stem for p in (REPO_ROOT / "cypher").glob("*.cypher")}
# Statements that clients run and the engine does not. Each is tested here on a real store:
# the reads against the engine's own read or the rules, the edit on an entered person, and the
# store load by rebuilding data/export/rules-only.json. family is not here: the export
# (src/everyheir/export.py) reads it too.
CLIENT_ONLY = {
    "clear_spouse_election",
    "election_eras",
    "engine_version",
    "load_store_nodes",
    "load_store_relationships",
    # The page's path steps and their citations, checked in tests/test_owner_path_steps.py.
    "owner_path_steps",
    "path_citations",
    "survivorship_rule",
}


def called_names() -> set[str]:
    names: set[str] = set()
    for path in SRC.glob("*.py"):
        names |= set(re.findall(r"\b(?:query|statements)\(\"([a-z_0-9]+)\"\)", path.read_text()))
    return names


def test_every_cypher_file_is_called_by_name_and_every_name_has_a_file() -> None:
    called = called_names()
    assert len(FILES) >= 20 and called
    assert FILES - called == CLIENT_ONLY, "files no code calls"
    assert called - FILES == set(), "names with no file"
    tests = "".join(p.read_text() for p in (REPO_ROOT / "tests").glob("test_*.py"))
    for name in CLIENT_ONLY:
        assert f'query("{name}")' in tests or f'"{name}"' in tests, name


NAMED = {"query", "statements"}


def _named(arg: ast.expr) -> bool:
    return isinstance(arg, ast.Call) and getattr(arg.func, "id", "") in NAMED


def _pass_through(tree: ast.Module) -> range:
    """Graph.query hands the statement it is given on to Relate; that is the one call allowed
    to pass on something other than query(<file>)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "Graph":
            for fn in node.body:
                if isinstance(fn, ast.FunctionDef) and fn.name == "query":
                    return range(fn.lineno, (fn.end_lineno or fn.lineno) + 1)
    return range(0)


def unnamed_statements(sources: dict[str, str] | None = None) -> list[str]:
    """Calls in any module under src/ that hand .query or .execute anything but
    query(<file>) or statements(<file>): a literal, a constant, an f-string or a variable."""
    if sources is None:
        sources = {p.name: p.read_text(encoding="utf-8") for p in sorted(SRC.glob("*.py"))}
    found = []
    for name, text in sorted(sources.items()):
        tree = ast.parse(text)
        allowed = _pass_through(tree) if name == "engine.py" else range(0)
        for call in ast.walk(tree):
            if (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr in {"query", "execute"}
                and call.args
                and not _named(call.args[0])
                and call.lineno not in allowed
            ):
                found.append(f"{name}:{call.lineno}")
    return found


def test_no_module_sends_cypher_of_its_own() -> None:
    assert len(list(SRC.glob("*.py"))) >= 10
    assert _pass_through(ast.parse(Path(engine.__file__).read_text(encoding="utf-8")))
    assert unnamed_statements() == []


def test_the_scan_finds_every_kind_of_unnamed_statement() -> None:
    planted = {
        "a.py": "def f(db):\n    db.execute('MATCH (n) RETURN n')\n",
        "b.py": "READ = 'MATCH (n) RETURN n'\ndef f(db):\n    return db.execute(READ).data\n",
        "c.py": "def f(g, x):\n    return g.query(f'MATCH (n {{id: {x}}}) RETURN n')\n",
        "d.py": "def f(g):\n    return g.query(query('deaths')), g.execute(statements('x'))\n",
        "engine.py": "class Graph:\n    def query(self, cypher):\n"
        "        return self.db.execute(cypher)\n\ndef g(db, cypher):\n"
        "    return db.execute(cypher)\n",
    }
    assert unnamed_statements(planted) == ["a.py:2", "b.py:3", "c.py:2", "engine.py:6"]


def test_the_simultaneous_death_statements_return_and_write_what_clients_rely_on() -> None:
    g = Graph.new(development=True)
    died = (date(2010, 5, 1), date(2010, 5, 1))
    g.add_person("x", "decedent", died=died)
    g.add_person("y", "spouse", died=died, alive_on=date(2010, 4, 1))
    rows = g.query(query("death_dates"), ids=["x", "y", "nobody"])
    assert sorted(rows, key=lambda r: r["id"]) == [
        {"id": "x", "died_from": died[0], "died_to": died[1], "alive_on": None},
        {"id": "y", "died_from": died[0], "died_to": died[1], "alive_on": date(2010, 4, 1)},
    ]
    g.query(query("add_simultaneous_death"), a="x", b="y")
    assert g.query("MATCH (:Person {id: 'x'})-[:DIED_WITH]->(q) RETURN q.id AS q") == [{"q": "y"}]


def test_the_edit_path_reads_return_the_columns_clients_rely_on() -> None:
    g = Graph.new(development=True)
    g.add_person("x", "decedent", died=(date(1920, 1, 1), date(1920, 12, 31)))
    g.add_person(
        "c", "child", born=(date(1900, 3, 1), date(1900, 3, 31)), alive_on=date(1930, 1, 1)
    )
    g.add_child("c", "x")
    assert g.query(query("person_dates"), id="c") == [
        {
            "name": "child",
            "born_from": date(1900, 3, 1),
            "born_to": date(1900, 3, 31),
            "died_from": None,
            "died_to": None,
            "alive_on": date(1930, 1, 1),
        }
    ]
    assert g.query(query("person_dates"), id="nobody") == []
    assert g.query(query("count_people"), ids=["x", "c", "nobody"]) == [{"n": 2}]
    assert g.query(query("settled_count")) == [{"n": 0}]
    g.settle("x")
    assert g.query(query("settled_count"))[0]["n"] > 0


RULES_ONLY = REPO_ROOT / "data" / "rules-only.rl"
RULES_ONLY_EXPORT = REPO_ROOT / "data" / "export" / "rules-only.json"


def test_the_election_eras_read_gives_every_era_that_needs_a_widows_election() -> None:
    book = load_rules()
    graph = Graph.open(RULES_ONLY, book)
    try:
        rows = graph.query(query("election_eras"))
    finally:
        graph.close()
    expected = [
        {"start": e.start.isoformat(), "end": e.end.isoformat() if e.end else None}
        for e in sorted(book.eras, key=lambda e: e.start)
        if e.spouse is not None and e.spouse.requires_election
    ]
    assert expected and rows == expected


def people(g: Graph) -> list[dict[str, Any]]:
    rows = [r for r in g.query(query("store_nodes")) if "Person" in r["labels"]]
    return sorted((dict(r["props"]) for r in rows), key=lambda p: str(p["id"]))


def test_the_clear_election_write_forgets_only_that_persons_election() -> None:
    g = Graph.new(development=True)
    died = (date(1950, 1, 1), date(1950, 1, 1))
    g.add_person("x", "decedent", died=died, sex="M", spouse_election="dower")
    g.add_person("y", "other", died=died, sex="M", spouse_election="dower")
    before = people(g)
    assert [p["spouse_election"] for p in before] == ["dower", "dower"]
    g.query(query("clear_spouse_election"), id="x")
    g.query(query("clear_spouse_election"), id="nobody")
    forgotten = {k: v for k, v in before[0].items() if k != "spouse_election"}
    assert people(g) == [forgotten, before[1]]


def _pairs(dates: dict[str, str]) -> list[dict[str, str]]:
    return [{"key": key, "value": value} for key, value in dates.items()]


def test_the_store_load_rebuilds_the_rules_only_export_in_an_empty_store() -> None:
    """The page and the phones open their own copy of the rules by loading the export's store
    section into an empty store: the same statements, read back, give the same content."""
    seed = json.loads(RULES_ONLY_EXPORT.read_text(encoding="utf-8"))["store"]
    assert seed["nodes"] and seed["relationships"]
    assert any(n["dates"] for n in seed["nodes"])
    nodes = [{**n, "dates": _pairs(n["dates"])} for n in seed["nodes"]]
    links = [{**r, "dates": _pairs(r["dates"])} for r in seed["relationships"]]
    graph = Graph(relate.Database(":memory:", preview=PREVIEW), load_rules())
    try:
        graph.query(query("ontology_set"), ontology=seed["ontology"])
        graph.query(query("ontology_apply"))
        graph.query(query("load_store_nodes"), nodes=nodes)
        graph.query(query("load_store_relationships"), relationships=links)
        assert export.graph_content(graph) == seed
    finally:
        graph.close()


def test_the_store_load_writes_a_relationship_date_back_as_a_date() -> None:
    """No relationship in the rules-only store has a date, so this one is planted in a store
    with no ontology."""
    graph = Graph(relate.Database(":memory:"), load_rules())
    try:
        nodes = [{"labels": ["Thing"], "properties": {"id": i}, "dates": []} for i in ("a", "b")]
        graph.query(query("load_store_nodes"), nodes=nodes)
        row: dict[str, Any] = {"type": "LINKED", "start": "a", "end": "b", "properties": {"n": 1}}
        row["dates"] = _pairs({"on": "1911-09-07"})
        graph.query(query("load_store_relationships"), relationships=[row])
        found = graph.query("MATCH (:Thing {id: 'a'})-[r:LINKED]->(:Thing {id: 'b'}) RETURN r")
        assert [dict(f["r"]) for f in found] == [{"n": 1, "on": date(1911, 9, 7)}]
    finally:
        graph.close()
