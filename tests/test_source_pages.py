"""sources/pages.json: a readable page for every statute quote in rules/georgia.json and every
opinion a family file quotes. Every URL's site and path come from sources/manifest.json, so a moved
source or a new quote without a page fails here. An Internet Archive page number can't come from the
manifest: it was looked up, its scan leaf is recorded, and it must be one of the manifest's own page
links for that book when the manifest lists any. Nothing is fetched."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlsplit

from everyheir.families import family_paths
from everyheir.rules import REPO_ROOT

PAGES = REPO_ROOT / "sources/pages.json"


def read_json(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def source_pages() -> dict[str, Any]:
    assert PAGES.is_file(), "sources/pages.json is missing"
    return read_json(PAGES)


def test_statute_pages_match_rule_quotes() -> None:
    rows = source_pages()["statutes"]
    rules = read_json(REPO_ROOT / "rules/georgia.json")
    expected = {
        (rule["id"], quote["id"]): (quote["source"], quote["file"])
        for rule in rules["eras"] + rules["survivorship"]
        for quote in rule["quotes"]
    }
    actual = {(row["rule"], row["quote"]): (row["source"], row["file"]) for row in rows}
    assert len(actual) == len(rows), "duplicate statute quote page"
    assert actual == expected


def test_opinion_pages_match_family_opinions() -> None:
    rows = source_pages()["opinions"]
    opinions = [read_json(path)["opinion"] for path in family_paths()]
    actual = {row["source"]: row["cite"] for row in rows}
    assert len(actual) == len(rows), "duplicate opinion page"
    assert actual.keys() == {opinion["source"] for opinion in opinions}
    for opinion in opinions:
        assert actual[opinion["source"]] == opinion["cite"]


def check_https(url: str) -> None:
    parts = urlsplit(url)
    assert parts.scheme == "https" and parts.hostname, url


def check_case_urls(row: dict[str, str], source: dict[str, Any]) -> None:
    assert source["kind"] == "court-opinion"
    bulk = urlsplit(source["url"])
    reporter, volume, folder, filename = bulk.path.strip("/").split("/")
    assert folder == "cases" and filename.endswith(".json"), source["url"]
    case = filename.removesuffix(".json")
    query = urlencode({"reporter": reporter, "volume": volume, "case": case})
    assert row["url"] == f"https://case.law/caselaw/?{query}"
    assert row["html"] == f"https://{bulk.netloc}/{reporter}/{volume}/html/{case}.html"
    check_https(row["html"])


def test_page_urls_follow_the_source_manifest() -> None:
    pages = source_pages()
    manifest = read_json(REPO_ROOT / "sources/manifest.json")
    sources = {source["id"]: source for source in manifest["sources"]}
    urls_by_file: dict[str, str] = {}
    for row in pages["statutes"]:
        url = row["url"]
        check_https(url)
        assert url == urls_by_file.setdefault(row["file"], url), row["file"]
        source = sources[row["source"]]
        source_url = urlsplit(source["url"])
        if source["kind"] == "court-opinion":
            check_case_urls(row, source)
        elif source_url.hostname == "archive.org":
            download = re.fullmatch(r"/download/([^/]+)/.+", source_url.path)
            assert download, source["url"]
            identifier = re.escape(download[1])
            page = re.fullmatch(rf"https://archive\.org/details/{identifier}/page/n(\d+)", url)
            assert page, url
            # The leaf comes from archive.org's search inside the book, and the page index from
            # page_numbers.json. A leaf never sits before its index, since leaves left out of the
            # reader still count as leaves.
            assert isinstance(row["scan_leaf"], int) and row["scan_leaf"] >= int(page[1]), row
            # When the manifest already names a page of this book, the link must be one of them.
            listed = [u for u in source.get("page_images", []) if "/page/n" in u]
            assert not listed or url in listed, (url, listed)
        elif source["kind"] == "session-law":
            assert url == source["page_images"][0]
        elif source.get("store") == "snippets":
            # Search snippets have no page image, so the readable page is the volume itself.
            assert url == source["url"] and row["file"] == source["path"], row
        else:
            extract = next(entry for entry in source["extracts"] if entry["path"] == row["file"])
            assert url == f"{source['url']}#{extract['from_id']}"

    for row in pages["opinions"]:
        check_https(row["url"])
        check_case_urls(row, sources[row["source"]])


def test_checked_urls_point_to_listed_pages() -> None:
    pages = source_pages()
    listed_urls = {
        row[field]
        for row in pages["statutes"] + pages["opinions"]
        for field in ("url", "html")
        if field in row
    }
    checked = pages["checked"]
    assert len(checked) == len({row["url"] for row in checked}) == 5
    for row in checked:
        assert row["url"] in listed_urls
        assert all(row[field].strip() for field in ("on", "how", "saw"))
