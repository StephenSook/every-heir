"""The README's "Questions the graph answers" table: each row's pattern is in its Cypher file,
each file only reads, and each query, run read-only on the committed store, gives the answer
the row's question asks for. The store's bytes are the same afterwards."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from typing import Any

import pytest

from everyheir import store
from everyheir.cypher import query
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT

ENGINE = REPO_ROOT / "docs/engine.md"
HEADING = "## Questions the graph answers"
WRITES = re.compile(r"\b(CREATE|MERGE|SET|DELETE|REMOVE|DETACH)\b")

Rows = list[dict[str, Any]]
# Each file the table names, the parameters it's run with, and what its rows must show.
RUNS: dict[str, tuple[dict[str, Any], Callable[[Rows], bool]]] = {
    "holdings": (
        {"tract": "reed-premises", "as_of": "1920-12-31"},
        lambda rows: (
            {"owner": "jc-reed", "num": "5", "den": "8", "paths": 2}.items()
            <= next(r for r in rows if r["owner"] == "jc-reed").items()
        ),
    ),
    "holdings_unclear": (
        {"tract": "reed-premises", "as_of": "1920-06-01"},
        lambda rows: [r["id"] for r in rows] == ["rachel-norman-reed"],
    ),
    "descendants": (
        {"x": "jj-reed"},
        lambda rows: [(r["id"], r["status"]) for r in rows] == [("jc-reed", "survives")],
    ),
    "spouses": (
        {"x": "jj-reed"},
        lambda rows: [(r["id"], r["status"]) for r in rows] == [("rachel-norman-reed", "survives")],
    ),
    "sum_shares": ({"x": "jj-reed"}, lambda rows: rows == [{"num": "1", "den": "1"}]),
    "deaths": (
        {},
        lambda rows: (
            [(r["id"], r["settled"]) for r in rows]
            == [("jj-reed", True), ("elizabeth-norman-reed", False), ("rachel-norman-reed", True)]
        ),
    ),
    "election_eras": ({}, lambda rows: rows == [{"start": "1863-01-01", "end": "1968-04-08"}]),
    "tract_holders": (
        {"tract": "reed-premises"},
        lambda rows: rows == [{"person": "jj-reed", "num": "1", "den": "1"}],
    ),
    "engine_version": ({}, lambda rows: rows == [{"version": "1.5.0"}]),
    "questions/owner_route": (
        {"tract": "reed-premises", "as_of": "1920-12-31"},
        lambda rows: (
            next(r for r in rows if r["owner"] == "jc-reed")["steps"]
            == "J. J. Reed, parent of J. C. Reed"
        ),
    ),
}


def table(readme: str) -> list[tuple[str, str, str]]:
    """(question, pattern, file) for each body row. A file is named as query() names it: its
    path under cypher/ without .cypher, so a question asked of a committed store can live in
    cypher/questions/. A pattern holding | is escaped as \\| in the table."""
    section = readme.split(HEADING, 1)[1].split("\n#", 1)[0]
    lines = [line for line in section.splitlines() if line.startswith("| ")]
    assert lines[:2] == ["| Question | Pattern | File |", "| --- | --- | --- |"], lines[:2]
    rows = []
    for line in lines[2:]:
        match = re.fullmatch(
            r"\| (.+?) \| `([^`]+)` \| "
            r"\[([\w.]+)\]\(\.\./cypher/((?:questions/)?[\w]+)\.cypher\) \|",
            line,
        )
        assert match is not None, line
        assert match[3] == f"{match[4].rsplit('/', 1)[-1]}.cypher", line
        rows.append((match[1], match[2].replace("\\|", "|"), match[4]))
    return rows


def problems(readme: str) -> list[str]:
    found = []
    rows = table(readme)
    if sorted(name for _, _, name in rows) != sorted(RUNS):
        found.append(f"files {[name for _, _, name in rows]}")
    for question, pattern, name in rows:
        path = REPO_ROOT / "cypher" / f"{name}.cypher"
        if not path.is_file():
            found.append(f"{name}: no such file")
            continue
        text = path.read_text(encoding="utf-8")
        if pattern not in text:
            found.append(f"{name}: does not hold {pattern}")
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))
        if WRITES.search(code):
            found.append(f"{name}: writes")
        if not question.endswith("?"):
            found.append(f"{name}: {question!r} is not a question")
    return found


def test_each_row_quotes_its_file_and_each_file_only_reads() -> None:
    assert problems(ENGINE.read_text(encoding="utf-8")) == []


def test_a_pattern_its_file_lacks_is_caught() -> None:
    readme = ENGINE.read_text(encoding="utf-8")
    planted = readme.replace(
        "`(r:Rule {requires_election: true})`", "`(r:Rule {verified: true})`", 1
    )
    assert planted != readme
    assert any("election_eras: does not hold" in p for p in problems(planted))


def test_each_query_answers_its_question_on_the_committed_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("RELATE_PREVIEW", raising=False)
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    graph = Graph.open(store.STORE)
    try:
        for name, (params, answers) in RUNS.items():
            rows = graph.query(query(name), **params)
            assert answers(rows), (name, rows)
    finally:
        graph.close()
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before
