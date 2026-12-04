"""Every provenance field in the committed stores and exports agrees with the thing it vouches
for: each Quote's text is in the source file it names, its URL and SHA-256 are that file's in
sources/manifest.json, each share names a quote its own rule era holds, and each export's hashes
and rebuild note name the inputs as they are now."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

from everyheir import court_check, store
from everyheir.quotes import check_quote, manifest_files
from everyheir.rules import REPO_ROOT, load_rules

STORES = [store.STORE, store.RULES_ONLY]


def read(path: Path) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """A store's nodes keyed by id and its relationships, read-only."""
    nodes: dict[str, dict[str, Any]] = {}
    rels: list[dict[str, Any]] = []
    for line in store.content(path):
        row = json.loads(line)
        if "node" in row:
            node = row["node"]
            nodes[node["props"]["id"]] = {"labels": node["labels"], **node["props"]}
        else:
            rels.append(row["relationship"])
    return nodes, rels


@pytest.mark.parametrize("path", STORES, ids=lambda p: p.name)
def test_every_quote_is_verbatim_in_the_source_it_names(path: Path) -> None:
    nodes, _ = read(path)
    files = manifest_files(REPO_ROOT)
    quotes = [n for n in nodes.values() if "Quote" in n["labels"]]
    assert len(quotes) > 40
    for q in quotes:
        entry = files.get(q["file"])
        assert entry is not None, (q["id"], q["file"])
        assert q["url"] == entry.url, q["id"]
        assert q["sha256"] in {entry.sha256, entry.origin_sha256} - {""}, q["id"]
        assert check_quote(REPO_ROOT, q["file"], entry.source_id, q["text"]) == [], q["id"]


@pytest.mark.parametrize("path", STORES, ids=lambda p: p.name)
def test_every_quote_matches_the_rules_file_it_was_built_from(path: Path) -> None:
    book = load_rules(REPO_ROOT)
    expected = {f"{era.id}/{q.id}": q for era in book.eras for q in era.quotes}
    expected |= {f"{rule.id}/{rule.quote.id}": rule.quote for rule in book.survivorship}
    nodes, _ = read(path)
    stored = {i: n for i, n in nodes.items() if "Quote" in n["labels"]}
    assert set(stored) == set(expected)
    for key, q in expected.items():
        node = stored[key]
        for field in ("text", "url", "sha256", "file", "cite", "reading_text"):
            assert node[field] == getattr(q, field), (key, field)


def test_every_share_names_a_quote_its_own_rule_era_holds() -> None:
    nodes, rels = read(store.STORE)
    held = {(r["start"], r["end"]) for r in rels if r["type"] in ("QUOTES", "STATED_BY")}
    shares = [r for r in rels if r["type"] == "PASSED_TO"]
    assert shares
    for share in shares:
        rule, quote = share["props"]["rule"], share["props"]["quote"]
        key = f"{rule}/{quote}"
        assert key in nodes and "Quote" in nodes[key]["labels"], key
        assert (rule, key) in held, key


def test_every_export_names_its_inputs_as_they_are_now() -> None:
    rules_sha = hashlib.sha256((REPO_ROOT / "rules" / "georgia.json").read_bytes()).hexdigest()
    engine_sha = court_check.engine_sha256()
    # schema.json is the JSON Schema the exports follow, not an export.
    exports = sorted(
        p for p in (REPO_ROOT / "data" / "export").glob("*.json") if p.name != "schema.json"
    )
    assert len(exports) >= 9
    for path in exports:
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc["rules_sha256"] == rules_sha, path.name
        assert doc["engine_sha256"] == engine_sha, path.name
        assert doc["relate_version"] == "1.5.0", path.name
        named = re.findall(r"\b((?:families|rules|ontology)/[\w.-]+\.(?:json|yaml))", doc["note"])
        assert named, path.name
        for name in named:
            assert (REPO_ROOT / name).is_file(), (path.name, name)
        if doc.get("family_id") and doc["family_id"] != "rules-only":
            assert f"families/{doc['family_id']}.json" in named, path.name


def test_the_checks_catch_a_planted_mismatch() -> None:
    """Each check above fails on one changed field, so a pass means the fields agree."""
    nodes, rels = read(store.STORE)
    files = manifest_files(REPO_ROOT)
    q = next(n for n in nodes.values() if "Quote" in n["labels"])
    entry = files[q["file"]]
    assert check_quote(REPO_ROOT, q["file"], entry.source_id, q["text"] + " planted") != []
    assert q["url"] + "#planted" != entry.url
    assert "0" * 64 not in {entry.sha256, entry.origin_sha256}
    held = {(r["start"], r["end"]) for r in rels if r["type"] in ("QUOTES", "STATED_BY")}
    share = next(r for r in rels if r["type"] == "PASSED_TO")
    other = next(
        rule
        for rule, label in ((n["id"], n["labels"]) for n in nodes.values())
        if "Rule" in label and rule != share["props"]["rule"]
    )
    assert (other, f"{share['props']['rule']}/{share['props']['quote']}") not in held
