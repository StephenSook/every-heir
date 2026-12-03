"""Each quote carries a short cite and a reading text for clients, made in one place.

`cite` is the label the rules file already gives the quote, used as link text. `reading_text`
joins the line-break hyphens of a scanned page by one rule and changes nothing else. The quote
checker still checks the verbatim text, and no share can change.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from everyheir import export, quotes, rules
from everyheir.engine import Graph
from everyheir.families import family_paths, load_family
from everyheir.rules import REPO_ROOT, load_rules


def raw_quotes() -> list[tuple[str, dict[str, Any]]]:
    data = json.loads((REPO_ROOT / "rules" / "georgia.json").read_text(encoding="utf-8"))
    eras = [(e["id"], q) for e in data["eras"] for q in e["quotes"]]
    return eras + [(s["id"], q) for s in data["survivorship"] for q in s["quotes"]]


@pytest.mark.parametrize(
    ("scanned", "reading"),
    [
        ("chil- dren", "children"),
        ("representa- tives of", "representatives of"),
        ("Her dower", "Her dower"),
        ("the first- Degree", "the first- Degree"),
        ("well-known", "well-known"),
        ("shares - one each", "shares - one each"),
        ("chil-  dren", "chil-  dren"),
        ("chil-\ndren", "chil-\ndren"),
        ("1- 2", "1- 2"),
    ],
)
def test_reading_text_joins_only_a_scan_line_break(scanned: str, reading: str) -> None:
    assert quotes.reading_text(scanned) == reading


def test_every_join_the_rule_makes_is_listed() -> None:
    joins = [
        (owner, q["id"], word) for owner, q in raw_quotes() for word in quotes.joins(q["text"])
    ]
    assert joins == [
        ("ga-1863-widow-elects", "spouse-and-descendants", "chil- dren"),
        ("ga-1863-widow-elects", "children-first-degree", "in- herit"),
        ("ga-1863-widow-elects", "children-first-degree", "ad- vancements"),
        ("ga-1863-widow-elects", "spouse-and-descendants-1933", "representa- tives"),
        ("ga-1863-widow-elects", "spouse-alone-1933", "pos- session"),
        ("ga-1863-widow-elects", "children-first-degree-1933", "in- herit"),
        ("ga-1863-widow-elects", "children-first-degree-1933", "advance- ments"),
        ("ga-1863-widow-elects", "children-first-degree-1933", "de- ceased"),
        ("ga-1969-widow-takes", "spouse-alone", "pos- session"),
        ("ga-1969-widow-takes", "children-first-degree", "in- herit"),
        ("ga-1969-widow-takes", "children-first-degree", "advance- ments"),
        ("ga-1969-widow-takes", "children-first-degree", "de- ceased"),
    ]
    for _, q in raw_quotes():
        expected = q["text"]
        for word in quotes.joins(q["text"]):
            expected = expected.replace(word, word.replace("- ", ""))
        assert quotes.reading_text(q["text"]) == expected


def test_every_quote_carries_its_cite_and_reading_text() -> None:
    book = load_rules()
    files = quotes.manifest_files(REPO_ROOT)
    loaded = {(e.id, q.id): q for e in book.eras for q in e.quotes}
    loaded |= {(s.id, s.quote.id): s.quote for s in book.survivorship}
    for owner, raw in raw_quotes():
        if (owner, raw["id"]) not in loaded:
            continue
        q = loaded[(owner, raw["id"])]
        assert raw["cite"] and q.cite == raw["cite"]
        assert q.text == raw["text"]
        assert q.reading_text == quotes.reading_text(raw["text"], files[q.file].reading)
    assert loaded[("ga-1863-widow-elects", "spouse-and-descendants")].cite == (
        "Code of 1863 § 2452(3)"
    )


def test_reading_text_never_feeds_the_quote_checker(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    real = quotes.check_quote

    def spy(root: Any, file: str, source: str, text: str) -> list[str]:
        seen.append(text)
        return real(root, file, source, text)

    monkeypatch.setattr(rules, "check_quote", spy)
    load_rules()
    verbatim = {q["text"] for _, q in raw_quotes()}
    readings = {quotes.reading_text(q["text"]) for _, q in raw_quotes()} - verbatim
    assert seen and set(seen) <= verbatim and not set(seen) & readings
    # Positive control: the checker refuses the reading text, so it could never pass for it.
    _, q = next(x for x in raw_quotes() if x[1]["id"] == "spouse-and-descendants")
    assert real(REPO_ROOT, q["file"], q["source"], quotes.reading_text(q["text"])) == [
        f"quote not found verbatim in {q['file']}"
    ]


def test_the_store_holds_each_quotes_cite_and_reading_text() -> None:
    book = load_rules()
    graph = Graph.new(book=book)
    try:
        rows = graph.query(
            "MATCH (q:Quote) RETURN q.id AS id, q.cite AS cite, q.text AS text,"
            " q.reading_text AS reading ORDER BY id"
        )
    finally:
        graph.close()
    expected = {f"{e.id}/{q.id}": q for e in book.eras for q in e.quotes}
    expected |= {f"{s.id}/{s.quote.id}": s.quote for s in book.survivorship}
    assert len(rows) == len(expected)
    for row in rows:
        q = expected[row["id"]]
        assert (row["cite"], row["text"], row["reading"]) == (q.cite, q.text, q.reading_text)


@pytest.mark.parametrize("path", family_paths(), ids=lambda p: p.stem)
def test_the_export_lists_every_cited_quote_once(path: Any) -> None:
    raw = load_family(path)
    book = load_rules()
    doc = export.build(raw, book)
    cited = sorted(
        {(d["era"], s["quote_id"]) for d in doc["deaths"] for s in d["shares"] if s["quote_id"]}
    )
    listed = [(q["era"], q["id"]) for q in doc["quotes"]]
    assert listed == cited
    by_key = {(e.id, q.id): q for e in book.eras for q in e.quotes}
    for entry in doc["quotes"]:
        q = by_key[(entry["era"], entry["id"])]
        assert entry == {
            "era": entry["era"],
            "id": q.id,
            "cite": q.cite,
            "text": q.text,
            "reading_text": q.reading_text,
            "url": q.url,
        }
