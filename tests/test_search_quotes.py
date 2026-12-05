"""Search the law: the full-text index quote_text over every Quote node's text, with Relate's
English analyzer so a word also finds its plural, and cypher/search_quotes.cypher, which returns
each matching quote with the era or survivorship rule that quotes it, its cite and its source.
Every committed store holds the index, a store without it is stale, and the "Search the law"
line in docs/try-it.md prints what that page shows."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from everyheir import search as search_law
from everyheir import store
from everyheir.cypher import query
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT, load_rules
from test_store import REED, reed_export

STORES = [
    store.STORE,
    REPO_ROOT / "data" / "rules-only.rl",
    REPO_ROOT / "data" / "court-families.rl",
]
INDEX = {
    "name": "quote_text",
    "entityType": "NODE",
    "labelsOrTypes": ["Quote"],
    "properties": ["text"],
    "options": {
        "indexConfig": {"fulltext.analyzer": "english", "fulltext.eventually_consistent": False}
    },
}
README = REPO_ROOT / "docs" / "try-it.md"
HEADING = "### Search the law"


def search(path: Path, words: str) -> list[dict[str, Any]]:
    graph = Graph.open(path)
    try:
        return graph.query(query("search_quotes"), q=words)
    finally:
        graph.close()


def quoted(quote_id: str) -> list[dict[str, str]]:
    """Each era that quotes `quote_id`, as the search returns it, from the rule book."""
    book = load_rules()
    return sorted(
        (
            {"quote": q.id, "era": era.id, "cite": q.cite, "source": q.url}
            for era in book.eras
            for q in era.quotes
            if q.id == quote_id
        ),
        key=lambda row: row["era"],
    )


@pytest.mark.parametrize("path", STORES, ids=lambda p: p.name)
def test_every_committed_store_holds_the_index(path: Path) -> None:
    graph = Graph.open(path)
    try:
        rows = graph.query(query("store_indexes"))
    finally:
        graph.close()
    assert rows == [INDEX]


def test_half_blood_finds_the_half_blood_quote_in_both_eras_that_quote_it() -> None:
    rows = search(store.STORE, "half-blood")
    assert rows == quoted("half-blood")
    assert [r["era"] for r in rows] == ["ga-ocga-53-2-1", "ga-ocga-53-2-1-2022"]
    assert {r["cite"] for r in rows} == {"O.C.G.A. 53-2-1(b)(2)"}


def test_widow_finds_the_quote_that_says_widows() -> None:
    """No quote says "widow"; one says "widows", and the English analyzer finds it."""
    rows = search(store.STORE, "widow")
    assert rows == quoted("seymour-date")
    book = load_rules()
    texts = {q.text for era in book.eras for q in era.quotes if q.id == "seymour-date"}
    assert texts and all("widows" in t and not re.search(r"\bwidow\b", t) for t in texts)


def test_a_word_no_quote_holds_finds_nothing() -> None:
    assert search(store.STORE, "telephone") == []


def test_the_search_reads_the_same_on_every_committed_store() -> None:
    assert {search(path, "half-blood") == quoted("half-blood") for path in STORES} == {True}


def test_a_store_without_the_index_is_stale(tmp_path: Path) -> None:
    copy = tmp_path / "every-heir.rl"
    shutil.copyfile(store.STORE, copy)
    graph = Graph.open(copy, writable=True)
    try:
        graph.query("DROP INDEX quote_text")
    finally:
        graph.close()
    assert store.content(copy) == store.content(store.STORE)
    found = store.problems(copy, reed_export(), REED, load_rules())
    assert found == [f"{copy} holds other full-text indexes than a rebuild"]


def section() -> str:
    text = README.read_text(encoding="utf-8")
    return text.split(f"\n{HEADING}\n", 1)[1].split("\n### ", 1)[0]


def test_the_readme_line_prints_what_the_readme_shows() -> None:
    (command,) = re.findall(r"(?ms)^```bash\n(.*?)^```$", section())
    (shown,) = re.findall(r"(?ms)^```text\n(.*?)^```$", section())
    assert "--read-only" in command and "cypher/search_quotes.cypher" in command
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
    result = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", command.strip()],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == shown


@pytest.mark.parametrize(
    ("text", "sent"),
    [
        ("widow", "widow"),
        ("half-blood", "half blood"),
        ("widow's share (1969)", "widow share 1969"),
        ("  ( ) - ' ", None),
        ("a", None),
        ("blood:x", "blood"),
        ("+ -", None),
        # Relate reads uppercase AND, OR and NOT as operators, so every word goes lowercase.
        ("WIDOW AND", "widow and"),
        ("NOT widow", "not widow"),
        ("widow OR telephone", "widow or telephone"),
        ("Half Blood", "half blood"),
    ],
)
def test_a_persons_text_is_cut_to_words_the_parser_reads(text: str, sent: str | None) -> None:
    assert search_law.terms(text) == sent


def test_text_with_marks_the_parser_refuses_still_searches() -> None:
    """Sent raw, "(" and an escaped hyphen are refused by Relate's parser and "s" matches nearly
    every quote. Cut to words they search cleanly, and text with no words searches nothing."""
    graph = Graph.open(store.STORE)
    try:
        found = {r["quote"] for r in search_law.search(graph, "(widow's)")}
        assert found == {"seymour-date"}
        assert search_law.search(graph, "( - )") == []
        assert search_law.search(graph, "half-blood") == quoted("half-blood")
    finally:
        graph.close()


def test_the_parity_vector_file_is_a_fresh_build() -> None:
    assert search_law.OUT.read_text(encoding="utf-8") == search_law.render()


def test_a_field_looking_term_and_operators_alone_search_safely() -> None:
    """Sent raw, "blood:x" reads as a field query and finds nothing, and "+ -" is refused. Cut to
    words, the first finds the half-blood quote and the second sends nothing."""
    doc = json.loads(search_law.OUT.read_text(encoding="utf-8"))
    rows = {v["text"]: v for v in doc["vectors"]}
    assert rows["blood:x"]["sent"] == "blood"
    assert {f["quote"] for f in rows["blood:x"]["found"]} == {"half-blood"}
    assert rows["+ -"] == {"text": "+ -", "sent": None, "found": []}
    assert rows["half-blood"]["sent"] == "half blood"
    assert rows["half-blood"]["found"] == [
        {"quote": q["quote"], "era": q["era"]} for q in quoted("half-blood")
    ]


def test_the_vectors_catch_a_port_with_an_ascii_word_rule() -> None:
    """A rule written as ASCII \\w{2,} passes the plain-word vectors but keeps "half_blood" whole
    and drops or splits accented letters. The file holds inputs where that rule sends other
    words, so a port that differs from search.py fails on them."""
    ascii_words = re.compile(r"\w{2,}", re.ASCII)
    doc = json.loads(search_law.OUT.read_text(encoding="utf-8"))
    rows = {v["text"]: v for v in doc["vectors"]}
    assert rows["half_blood"]["sent"] == "half blood"
    assert rows["née"]["sent"] == "née"
    assert rows["naïve widow"]["sent"] == "naïve widow"
    assert {f["quote"] for f in rows["naïve widow"]["found"]} == {"seymour-date"}
    for text in ("half_blood", "née", "naïve widow"):
        ascii_sent = " ".join(ascii_words.findall(text)) or None
        assert ascii_sent != rows[text]["sent"], text


def test_operator_words_in_capitals_search_as_plain_words() -> None:
    """Sent as typed, "WIDOW AND" makes Relate's parser stop ("an operator needs a term after
    it") and "NOT widow" finds nothing. Lowercased, both read as words and find what "widow"
    finds, and so does "widow OR telephone"."""
    graph = Graph.open(store.STORE)
    try:
        widow = search_law.search(graph, "widow")
        assert len(widow) == 2
        for text in ("WIDOW AND", "NOT widow", "widow OR telephone", "AND"):
            got = search_law.search(graph, text)
            assert got == (widow if text != "AND" else []), text
    finally:
        graph.close()
    doc = json.loads(search_law.OUT.read_text(encoding="utf-8"))
    rows = {v["text"]: v for v in doc["vectors"]}
    for text in ("WIDOW AND", "NOT widow", "widow OR telephone"):
        assert rows[text]["found"] == rows["widow"]["found"], text
    assert rows["Half Blood"]["sent"] == "half blood"
    # A port that lowercases only ASCII would send "naÏve" and miss the match.
    assert rows["NAÏVE WIDOW"]["sent"] == "naïve widow"
    assert rows["NAÏVE WIDOW"]["found"] == rows["naïve widow"]["found"]
