"""The 1982 Official Code is read from Google Books search snippets of two printings, saved once
and committed as sources/ga-1982-ocga/<volume>.json. Each snippet keeps the query, feed URL and
fetch time it came from and the SHA-256 of the feed answer, and each file says how it was read."""

from __future__ import annotations

import json
import re
from typing import Any

from everyheir.quotes import OCR_SPACING, manifest_files, reading_text
from everyheir.rules import REPO_ROOT

LABEL = "1982 Official Code, read from search snippets of two printings. No page image."
VOLUMES = {"OBhKAQAAIAAJ": 42, "mM9JAQAAIAAJ": 24}


def snippet_sources() -> dict[str, dict[str, Any]]:
    files = manifest_files(REPO_ROOT)
    manifest = json.loads((REPO_ROOT / "sources" / "manifest.json").read_text(encoding="utf-8"))
    found = {}
    for source in manifest["sources"]:
        if source["store"] == "snippets":
            assert files[source["path"]].reading == OCR_SPACING
            found[source["path"]] = source
    assert len(found) == len(VOLUMES), "a check over no snippet source proves nothing"
    return found


def test_both_printings_are_snippet_sources_with_the_label() -> None:
    sources = snippet_sources()
    assert sorted(sources) == sorted(f"sources/ga-1982-ocga/{v}.json" for v in VOLUMES)
    for path, source in sources.items():
        doc = json.loads((REPO_ROOT / path).read_text(encoding="utf-8"))
        assert doc["volume"] in path and doc["read_as"] == LABEL
        assert LABEL in source["title"] and doc["volume"] in source["url"]
        assert len(doc["snippets"]) == VOLUMES[doc["volume"]]


def test_every_snippet_keeps_where_it_came_from() -> None:
    for path in snippet_sources():
        doc = json.loads((REPO_ROOT / path).read_text(encoding="utf-8"))
        for s in doc["snippets"]:
            assert set(s) == {"query", "feed_url", "fetched_utc", "feed_sha256", "text"}
            assert s["feed_url"].startswith("https://www.google.com/books/feeds/volumes?q=")
            assert re.fullmatch(r"[0-9a-f]{64}", s["feed_sha256"])
            assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", s["fetched_utc"])
            assert s["text"] == " ".join(s["text"].split()) and s["text"]


def test_the_reading_rule_changes_only_spaces_in_every_snippet() -> None:
    """Beyond the line-break join every source gets ("rep- resentatives" reads
    "representatives"), the OCR rule only closes up spaces."""
    joins = 0
    for path in snippet_sources():
        doc = json.loads((REPO_ROOT / path).read_text(encoding="utf-8"))
        for s in doc["snippets"]:
            read = reading_text(s["text"], OCR_SPACING)
            plain = reading_text(s["text"])
            assert "".join(read.split()) == "".join(plain.split())
            joins += plain != s["text"]
    assert joins >= 1
