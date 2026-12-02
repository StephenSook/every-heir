"""Every client runs the same Cypher: each file under cypher/ is called by name from the
engine, each name the engine calls has a file, and the engine sends no Cypher of its own."""

from __future__ import annotations

import ast
import re
from datetime import date
from pathlib import Path

from everyheir import engine
from everyheir.cypher import query
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT

SRC = REPO_ROOT / "src" / "everyheir"
FILES = {p.stem for p in (REPO_ROOT / "cypher").glob("*.cypher")}
# Reads that clients run and the engine does not; each is tested against the engine's own read.
# family is not here: the export (src/everyheir/export.py) reads it too.
CLIENT_READS = {"engine_version", "survivorship_rule"}


def called_names() -> set[str]:
    names: set[str] = set()
    for path in SRC.glob("*.py"):
        names |= set(re.findall(r"\b(?:query|statements)\(\"([a-z_0-9]+)\"\)", path.read_text()))
    return names


def test_every_cypher_file_is_called_by_name_and_every_name_has_a_file() -> None:
    called = called_names()
    assert len(FILES) >= 20 and called
    assert FILES - called == CLIENT_READS, "files no code calls"
    assert called - FILES == set(), "names with no file"
    tests = "".join(p.read_text() for p in (REPO_ROOT / "tests").glob("test_*.py"))
    for name in CLIENT_READS:
        assert f'query("{name}")' in tests or f'"{name}"' in tests, name


def inline_callers() -> set[str]:
    """Functions in engine.py that pass self.query a string instead of query(<file>)."""
    tree = ast.parse(Path(engine.__file__).read_text(encoding="utf-8"))
    found: set[str] = set()
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef):
            continue
        for call in ast.walk(fn):
            if (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr == "query"
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id == "self"
                and call.args
                and not (
                    isinstance(call.args[0], ast.Call)
                    and getattr(call.args[0].func, "id", "") == "query"
                )
            ):
                found.add(fn.name)
    return found


def literal_calls() -> list[str]:
    """Calls anywhere under src/ that hand .query or .execute a string written in place."""
    found = []
    for path in sorted(SRC.glob("*.py")):
        for call in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr in {"query", "execute"}
                and call.args
                and isinstance(call.args[0], (ast.Constant, ast.JoinedStr, ast.BinOp))
            ):
                found.append(f"{path.name}:{call.lineno}")
    return found


def test_the_engine_sends_no_inline_cypher() -> None:
    assert inline_callers() == set()
    assert literal_calls() == []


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
