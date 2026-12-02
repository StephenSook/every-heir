"""data/export/<id>.json: one family's facts, each death's outcome and the expected holdings,
for the page's worker and for parity tests. Built by scripts/build_store.py from the family
file, the rules and the engine; the facts are read back from the store."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from everyheir import court_check as cc
from everyheir import export
from everyheir.engine import Refusal, Settlement
from everyheir.families import build_graph, family_paths, load_family
from everyheir.rules import REPO_ROOT, load_rules

EXPORT_DIR = REPO_ROOT / "data" / "export"
SCHEMA = json.loads((EXPORT_DIR / "schema.json").read_text(encoding="utf-8"))
FAMILIES = [load_family(p) for p in family_paths(REPO_ROOT)]
RELEASE = json.loads(
    (REPO_ROOT / "results" / "check-opinions-release.json").read_text(encoding="utf-8")
)


def committed(family_id: str) -> dict[str, Any]:
    out: dict[str, Any] = json.loads((EXPORT_DIR / f"{family_id}.json").read_text(encoding="utf-8"))
    return out


def test_there_is_one_export_per_family_and_nothing_else() -> None:
    """Besides the schema, the only other file is rules-only.json, which
    tests/test_rules_only_export.py checks."""
    assert len(FAMILIES) >= 9
    files = {p.name for p in EXPORT_DIR.glob("*.json")} - {"schema.json"}
    assert files == {f"{raw['id']}.json" for raw in FAMILIES} | {"rules-only.json"}


def test_the_schema_is_valid_and_every_export_matches_it() -> None:
    jsonschema.Draft202012Validator.check_schema(SCHEMA)
    for raw in FAMILIES:
        jsonschema.validate(committed(raw["id"]), SCHEMA, cls=jsonschema.Draft202012Validator)


def test_the_schema_refuses_an_extra_key_and_a_number_written_as_an_int() -> None:
    doc = committed("reed-v-norman")
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**doc, "store_sha256": "x"}, SCHEMA)
    row = next(iter(doc["expected"].values()))[0]
    bad = {**doc, "expected": {"1900-01-01": [{**row, "num": 1}]}}
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, SCHEMA)


@pytest.mark.parametrize("raw", FAMILIES, ids=lambda r: r["id"])
def test_the_committed_export_equals_a_fresh_build(raw: dict[str, Any]) -> None:
    path = EXPORT_DIR / f"{raw['id']}.json"
    assert path.read_text(encoding="utf-8") == export.render(raw, load_rules())


def test_two_builds_give_the_same_bytes() -> None:
    raw = next(r for r in FAMILIES if r["id"] == "reed-v-norman")
    assert export.render(raw, load_rules()) == export.render(raw, load_rules())


def test_export_round_trip_counts() -> None:
    """The facts in the export are what the store holds, and the store holds the family file."""
    book = load_rules()
    for raw in FAMILIES:
        doc = committed(raw["id"])
        graph = build_graph(raw, book)
        counts = {
            "people": "MATCH (p:Person) RETURN count(p) AS n",
            "child_of": "MATCH ()-[r:CHILD_OF]->() RETURN count(r) AS n",
            "married": "MATCH ()-[r:MARRIED]->() RETURN count(r) AS n",
            "died_with": "MATCH ()-[r:DIED_WITH]->() RETURN count(r) AS n",
            "tracts": "MATCH (t:Tract) RETURN count(t) AS n",
            "held": "MATCH ()-[r:HELD]->() RETURN count(r) AS n",
        }
        for key, cypher in counts.items():
            assert len(doc["facts"][key]) == graph.query(cypher)[0]["n"], (raw["id"], key)
        assert len(doc["facts"]["people"]) == len(raw["people"])
        assert len(doc["facts"]["child_of"]) == len(raw["children"])
        assert len(doc["facts"]["held"]) == len(raw["holdings"])
        graph.close()


def results_family(family_id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(f for f in RELEASE["families"] if f["id"] == family_id)
    return found


@pytest.mark.parametrize("raw", FAMILIES, ids=lambda r: r["id"])
def test_expected_holdings_equal_the_court_checks_timeline(raw: dict[str, Any]) -> None:
    """The same as-of dates and owners the release court check records for this family."""
    doc = committed(raw["id"])
    timeline = results_family(raw["id"])["holdings_after_each_death"]
    assert list(doc["expected"]) == [step["as_of"] for step in timeline]
    for step in timeline:
        asof, state = step["as_of"], step["tracts"]
        got: dict[str, list[list[str]]] = {}
        for row in doc["expected"][asof]:
            share = Fraction(int(row["num"]), int(row["den"]))
            got.setdefault(row["tract"], []).append([row["owner"], f"{share}"])
        want = {t: [[o, str(Fraction(s))] for o, s in owners] for t, owners in state.items()}
        assert got == want, (raw["id"], asof)


@pytest.mark.parametrize("raw", FAMILIES, ids=lambda r: r["id"])
def test_each_death_matches_the_court_check(raw: dict[str, Any]) -> None:
    doc = committed(raw["id"])
    want = results_family(raw["id"])["deaths"]
    got = [
        {k: d[k] for k in ("person", "settled", "era", "person_checked", "codes")}
        for d in doc["deaths"]
    ]
    assert got == want
    for death in doc["deaths"]:
        if death["settled"]:
            total = sum(Fraction(int(s["num"]), int(s["den"])) for s in death["shares"])
            assert total == 1, (raw["id"], death["person"])
        else:
            assert death["shares"] == []


def test_reed_ends_with_the_courts_figures() -> None:
    doc = committed("reed-v-norman")
    last = list(doc["expected"].values())[-1]
    shares = {r["owner"]: Fraction(int(r["num"]), int(r["den"])) for r in last}
    assert shares["jc-reed"] == Fraction(5, 8)
    assert shares["jb-norman"] == shares["dj-norman"] == Fraction(1, 8)
    assert sum(shares.values()) == 1


def test_the_export_names_its_inputs_and_not_the_store_hash() -> None:
    book = load_rules()
    for raw in FAMILIES:
        doc = committed(raw["id"])
        assert doc["rules_sha256"] == book.sha256
        assert doc["engine_sha256"] == cc.engine_sha256()
        assert doc["relate_version"] == "1.5.0"
        assert doc["mode"] == "release"
        assert "store_sha256" not in doc
        assert "Not legal advice" in doc["note"]


def test_the_export_writer_refuses_a_family_the_loader_refuses(tmp_path: Path) -> None:
    raw = dict(next(r for r in FAMILIES if r["id"] == "reed-v-norman"))
    raw["people"] = [*raw["people"], raw["people"][0]]
    with pytest.raises(export.ExportError, match="entered twice"):
        export.render(raw, load_rules())


def test_settle_in_order_matches_the_export_replay() -> None:
    raw = load_family(REPO_ROOT / "families" / "jones-v-alexander.json")
    book = load_rules()
    graph = build_graph(raw, book, False)
    try:
        results = export.settle_in_order(graph, raw)
    finally:
        graph.close()
    graph = build_graph(raw, book, False)
    try:
        deaths = export.replay(graph, raw)
    finally:
        graph.close()
    assert [p for p, _ in results] == [d["person"] for d in deaths] == raw["deaths"]
    assert isinstance(results[0][1], Settlement) and isinstance(results[1][1], Refusal)
