"""cypher/owner_path_steps.cypher gives every path behind holdings, step by step, along typed links
only, and cypher/path_citations.cypher gives each rule and quote a share cites, once. On every
court family's recorded dates, the steps are owner_paths' rows in the same order, each owner's
steps multiply and add up to the holdings share and path count, and each step's share, rule,
quote and death range, and each cited rule's title and quote's text, are the export's own."""

from __future__ import annotations

import json
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from everyheir import export
from everyheir.cypher import query
from everyheir.families import build_graph, load_family
from everyheir.rules import REPO_ROOT, load_rules

EXPORTS = sorted(
    path
    for path in (REPO_ROOT / "data" / "export").glob("*.json")
    if path.name not in ("schema.json", "rules-only.json")
)


def _iso(value: Any) -> str:
    return value.isoformat() if isinstance(value, date) else str(value)


@pytest.mark.parametrize("path", EXPORTS, ids=lambda p: p.stem)
def test_the_typed_steps_rebuild_every_owner_share_from_the_exports_own_facts(path: Path) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    raw = load_family(REPO_ROOT / "families" / f"{doc['family_id']}.json")
    book = load_rules()
    shares = {
        (d["person"], s["heir"]): (Fraction(int(s["num"]), int(s["den"])), d["era"], s["quote_id"])
        for d in doc["deaths"]
        if d["settled"]
        for s in d["shares"]
    }
    people = {p["id"]: p for p in doc["facts"]["people"]}
    titles = {era.id: era.title for era in book.eras}
    quotes = {(q["era"], q["id"]): q for q in doc["quotes"]}
    graph = build_graph(raw, book, False)
    try:
        export.replay(graph, raw)
        cited = {(r["rule"], r["quote"]): r for r in graph.query(query("path_citations"))}
        assert set(cited) == {(era, quote) for _, era, quote in shares.values()}
        for (era, quote), row in cited.items():
            assert row["title"] == titles[era] and row["verified"] is True and row["sha256"]
            assert row["undated"] == []
            for field in ("cite", "text", "url", "reading_text"):
                assert row[field] == quotes[(era, quote)][field], (era, quote, field)
        checked = 0
        for as_of, rows in doc["expected"].items():
            for tract in sorted({row["tract"] for row in rows}):
                params = {"tract": tract, "as_of": as_of, "owner": None}
                steps = graph.query(query("owner_path_steps"), **params)
                paths = graph.query(query("owner_paths"), **params)
                assert [(r["owner"], r["path"]) for r in steps] == [
                    (r["owner"], r["path"]) for r in paths
                ]
                by_owner: dict[str, list[Fraction]] = {}
                for row in steps:
                    product = Fraction(row["held_num"], row["held_den"])
                    assert row["ids"][0] == row["start"] and row["ids"][-1] == row["owner"]
                    assert len(row["steps"]) == len(row["ids"]) - 1
                    for (decedent, heir), step in zip(
                        zip(row["ids"], row["ids"][1:], strict=False), row["steps"], strict=True
                    ):
                        share, era, quote = shares[(decedent, heir)]
                        assert Fraction(step["num"], step["den"]) == share
                        assert (step["rule"], step["quote"]) == (era, quote)
                        death = people[decedent]
                        assert (_iso(step["died_from"]), _iso(step["died_to"])) == (
                            death["died_from"],
                            death["died_to"],
                        )
                        assert set(step) == {"num", "den", "rule", "quote", "died_from", "died_to"}
                        product *= share
                    by_owner.setdefault(row["owner"], []).append(product)
                for row in (r for r in rows if r["tract"] == tract):
                    found = by_owner[row["owner"]]
                    assert len(found) == row["paths"], row
                    assert sum(found) == Fraction(int(row["num"]), int(row["den"])), row
                    checked += 1
        if doc["expected"]:
            assert checked > 0
    finally:
        graph.close()


@pytest.mark.parametrize(
    ("name", "links"),
    [
        ("owner_path_steps", (":HELD]", "[:PASSED_TO]")),
        ("path_citations", ("[e:PASSED_TO]", "[:QUOTES")),
    ],
)
def test_the_path_reads_follow_typed_links_only(name: str, links: tuple[str, ...]) -> None:
    text = (REPO_ROOT / "cypher" / f"{name}.cypher").read_text(encoding="utf-8")
    statement = "\n".join(line for line in text.splitlines() if not line.startswith("//"))
    assert all(link in statement for link in links)
    assert "-[]-" not in statement and "-[r]->" not in statement and "(n)" not in statement


def test_a_citation_the_store_lacks_comes_back_empty(tmp_path: Path) -> None:
    """A share citing a quote its rule doesn't hold: the citation read names it with no text, so
    the page can refuse the graph before showing a path."""
    copy = tmp_path / "planted.rl"
    copy.write_bytes((REPO_ROOT / "data" / "every-heir.rl").read_bytes())
    import relate

    db = relate.Database(str(copy))
    try:
        db.execute(
            "MATCH ()-[e:PASSED_TO]->(:Person {id: 'dj-norman'}) SET e.quote = 'missing-quote'"
        )
        rows = db.execute(query("path_citations")).data
    finally:
        db.close()
    (missing,) = [r for r in rows if r["quote"] == "missing-quote"]
    assert missing["title"] and missing["sha256"] is None and missing["text"] is None


def test_a_share_with_no_full_death_range_is_named(tmp_path: Path) -> None:
    """The page replays into a plain database, which holds a share with no died_from. The citation
    read names its decedent, so the page can refuse the graph before showing that step."""
    import relate

    db = relate.Database(str(tmp_path / "plain.rl"))
    try:
        db.execute(
            "CREATE (:Rule {id: 'r', title: 'T', verified: true})-[:QUOTES {id: 'q'}]->"
            "(:Quote {sha256: 's', cite: 'c', text: 't', url: 'u', reading_text: 'r'})"
        )
        db.execute(
            "CREATE (:Person {id: 'a'})-[:PASSED_TO {rule: 'r', quote: 'q', num: 1, den: 1,"
            " died_to: date('1900-01-01')}]->(:Person {id: 'b'})"
        )
        db.execute(
            "CREATE (:Person {id: 'c'})-[:PASSED_TO {rule: 'r', quote: 'q', num: 1, den: 1,"
            " died_from: date('1900-01-01'), died_to: date('1900-01-01')}]->(:Person {id: 'e'})"
        )
        (row,) = db.execute(query("path_citations")).data
    finally:
        db.close()
    assert row["undated"] == ["a"] and row["text"] == "t"
