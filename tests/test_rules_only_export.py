"""data/export/rules-only.json: what data/rules-only.rl holds, written as JSON so a client can
build its empty graph without opening a .rl file. The page's build used to open the .rl with
the native Relate package, which needs a newer glibc than some build hosts have. JSON needs
nothing.

The file uses the family export format with no family in it (facts, deaths, quotes and
expected all empty) plus a `store` section: the ontology, every constraint, every node and
every relationship, as the store check reads them."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import jsonschema
import pytest

from everyheir import court_check as cc
from everyheir import export, store
from everyheir.engine import Graph
from everyheir.families import family_paths, load_family
from everyheir.rules import REPO_ROOT, load_rules

EXPORT_DIR = REPO_ROOT / "data" / "export"
PATH = EXPORT_DIR / "rules-only.json"
SCHEMA = json.loads((EXPORT_DIR / "schema.json").read_text(encoding="utf-8"))


def committed() -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(PATH.read_text(encoding="utf-8"))
    return doc


def validate(doc: dict[str, Any]) -> None:
    jsonschema.validate(doc, SCHEMA, cls=jsonschema.Draft202012Validator)


def test_the_committed_file_equals_a_fresh_export() -> None:
    assert PATH.read_text(encoding="utf-8") == export.render_rules_only(load_rules())


def test_it_matches_the_schema_and_holds_no_family() -> None:
    doc = committed()
    validate(doc)
    assert doc["set"] == "rules-only" and doc["family_id"] == "rules-only"
    assert doc["facts"] and all(v == [] for v in doc["facts"].values())
    assert doc["deaths"] == [] and doc["quotes"] == [] and doc["expected"] == {}
    assert doc["rules_sha256"] == load_rules().sha256
    assert doc["engine_sha256"] == cc.engine_sha256()
    assert doc["relate_version"] == "1.5.0"
    assert "Not legal advice" in doc["note"]
    assert {"Rule", "Quote", "SurvivorshipRule"} == {
        label for node in doc["store"]["nodes"] for label in node["labels"]
    }


def test_it_holds_what_the_committed_store_holds() -> None:
    """Read data/rules-only.rl read-only, the same way, and compare. The counts come from the
    store itself, never from a number written here."""
    before = hashlib.sha256(store.RULES_ONLY.read_bytes()).hexdigest()
    graph = Graph.open(store.RULES_ONLY)
    try:
        held = export.graph_content(graph)
    finally:
        graph.close()
    doc = committed()["store"]
    assert held == doc
    counts = store.counts(store.RULES_ONLY)
    assert len(doc["nodes"]) == counts["nodes"] > 0
    assert len(doc["relationships"]) == counts["relationships"] > 0
    assert doc["ontology"] == store.ontology(store.RULES_ONLY)
    lines = sorted(json.dumps(c, sort_keys=True) for c in doc["constraints"])
    assert lines == store.constraints(store.RULES_ONLY) and lines
    assert hashlib.sha256(store.RULES_ONLY.read_bytes()).hexdigest() == before


def test_every_relationship_end_names_exactly_one_node() -> None:
    doc = committed()["store"]
    ids = [node["properties"]["id"] for node in doc["nodes"]]
    assert len(ids) == len(set(ids))
    for rel in doc["relationships"]:
        assert rel["start"] in ids and rel["end"] in ids, rel


def test_dates_are_kept_apart_exactly_where_the_store_types_them_as_dates() -> None:
    """A client can't tell a date from a string in JSON, so dates sit in `dates`. Which
    properties are dates comes from the store's own property-type constraints."""
    doc = committed()["store"]
    typed = {
        (c["labelsOrTypes"][0], c["properties"][0])
        for c in doc["constraints"]
        if c["type"] == "NODE_PROPERTY_TYPE" and c["propertyType"] == "DATE"
    }
    seen = 0
    for node in doc["nodes"]:
        (label,) = node["labels"]
        dates = {key for (lab, key) in typed if lab == label}
        assert set(node["dates"]) <= dates, node
        assert not set(node["properties"]) & dates, node
        seen += len(node["dates"])
    assert seen > 0


def test_the_schema_keeps_the_store_to_the_rules_only_file() -> None:
    reed = json.loads((EXPORT_DIR / "reed-v-norman.json").read_text(encoding="utf-8"))
    doc = committed()
    node = doc["store"]["nodes"][0]
    bad = [
        {**reed, "store": doc["store"]},
        {k: v for k, v in doc.items() if k != "store"},
        {**doc, "deaths": reed["deaths"]},
        {**doc, "facts": reed["facts"]},
        {**doc, "expected": reed["expected"]},
        {**doc, "store": {**doc["store"], "nodes": [{**node, "properties": {"id": 1.5}}]}},
    ]
    for wrong in bad:
        with pytest.raises(jsonschema.ValidationError):
            validate(wrong)


def test_the_export_refuses_a_value_it_cannot_carry_exactly() -> None:
    for value in (1.5, 2**53, [1.5]):
        with pytest.raises(export.ExportError):
            export.carry(value)
    assert export.carry(["a", 1, True]) == ["a", 1, True]


def test_no_family_file_takes_the_rules_only_name() -> None:
    assert all(load_family(p)["id"] != export.RULES_ONLY_ID for p in family_paths(REPO_ROOT))


def test_the_check_flags_a_store_that_disagrees_with_the_export() -> None:
    doc = committed()
    assert store.rules_only_export_problems(store.RULES_ONLY, doc) == []
    first, *rest = doc["store"]["nodes"]
    moved = {**first, "properties": {**first["properties"], "id": "changed"}}
    changed = {**doc, "store": {**doc["store"], "nodes": [moved, *rest]}}
    assert store.rules_only_export_problems(store.RULES_ONLY, changed) == [
        "data/rules-only.rl holds other content than data/export/rules-only.json"
    ]
