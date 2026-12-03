"""data/export/<id>.json: one family's facts, each death's outcome and the expected holdings,
for the page's worker and for parity tests. Built by scripts/build_store.py from the family
file, the rules and the engine; the facts are read back from the store."""

from __future__ import annotations

import hashlib
import json
import runpy
from fractions import Fraction
from functools import cache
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


def test_the_committed_schema_checks_the_fresh_exports(tmp_path: Path) -> None:
    builder = runpy.run_path(str(REPO_ROOT / "scripts/build_store.py"))
    paths = builder["build_exports"](tmp_path)
    assert paths and all(path.parent == tmp_path for path in paths)
    validator = jsonschema.Draft202012Validator(SCHEMA)
    for path in paths:
        validator.validate(json.loads(path.read_text()))
    reed = json.loads((tmp_path / "reed-v-norman.json").read_text())
    del reed["facts"]["child_of"][0]["quote"]
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(reed)


def court_people() -> list[dict[str, Any]]:
    return [
        person
        for path in sorted(EXPORT_DIR.glob("*.json"))
        if path.name != "schema.json"
        for doc in [json.loads(path.read_text(encoding="utf-8"))]
        if doc.get("set") in ("development", "held-out")
        for person in doc["facts"]["people"]
    ]


def fires(condition: dict[str, Any], people: list[dict[str, Any]]) -> bool:
    """True when the rule's own "if" holds for some exported person, judged by the validator."""
    validator = jsonschema.Draft202012Validator(condition)
    return any(validator.is_valid(person) for person in people)


def test_every_court_evidence_rule_fires_on_a_committed_export() -> None:
    """Each "if this fact is recorded, its evidence is required" rule holds for some person in a
    committed court export, so no rule passes because it can never apply."""
    court = SCHEMA["allOf"][0]["then"]["properties"]["facts"]["properties"]["people"]["items"]
    people = court_people()
    assert people and court["allOf"]
    for rule in court["allOf"]:
        assert fires(rule["if"], people), rule["if"]
    # Positive control: a condition no export meets is caught, even on a field exports carry.
    never = {"required": ["spouse_election"], "properties": {"spouse_election": {"const": "x"}}}
    assert not fires(never, people)


@pytest.mark.parametrize(
    ("person_id", "missing_field"),
    [
        pytest.param("jj-reed", "spouse_election", id="missing-election"),
        pytest.param("jj-reed", None, id="empty-evidence"),
        pytest.param("jj-reed", "sex", id="missing-sex"),
        pytest.param("jj-reed", "died", id="missing-death"),
        pytest.param("jc-reed", "born", id="missing-birth"),
        pytest.param("jc-reed", "alive_on", id="missing-alive-on"),
    ],
)
def test_the_schema_requires_evidence_for_recorded_person_facts(
    person_id: str, missing_field: str | None
) -> None:
    raw = next(r for r in FAMILIES if r["id"] == "reed-v-norman")
    reed = export.build(raw, load_rules())
    validator = jsonschema.Draft202012Validator(SCHEMA)
    validator.validate(reed)

    person = next(p for p in reed["facts"]["people"] if p["id"] == person_id)
    if missing_field is None:
        person["evidence"].clear()
    else:
        del person["evidence"][missing_field]
    with pytest.raises(jsonschema.ValidationError, match="is a required property") as caught:
        validator.validate(reed)
    assert caught.value.path[-1] == "evidence"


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


def test_reed_child_link_carries_the_opinion_sentence_and_cite() -> None:
    raw = load_family(REPO_ROOT / "families/reed-v-norman.json")
    edge = next(c for c in raw["children"] if (c["child"], c["parent"]) == ("jc-reed", "jj-reed"))
    links = export.build(raw, load_rules())["facts"]["child_of"]
    link = next(c for c in links if (c["child"], c["parent"]) == ("jc-reed", "jj-reed"))
    assert link["quote"] == edge["quote"]
    assert link["cite"] == "Reed v. Norman, 157 Ga. 183 (1924)"


@pytest.mark.parametrize("raw", FAMILIES, ids=lambda r: r["id"])
def test_every_fact_carries_opinion_evidence(raw: dict[str, Any]) -> None:
    facts = export.build(raw, load_rules())["facts"]
    for rows in facts.values():
        for row in rows:
            assert row["quote"].strip()
            assert row["cite"] == raw["opinion"]["cite"]
    people = {p["id"]: p for p in raw["people"]}
    for person in facts["people"]:
        pid = person["id"]
        evidence = people[pid]["evidence"]
        assert person["evidence"] == evidence
        if evidence:
            assert any(person["quote"] in lines for lines in evidence.values())
    children = {(c["child"], c["parent"]): c["quote"] for c in raw["children"]}
    for link in facts["child_of"]:
        assert link["quote"] == children[link["child"], link["parent"]]
    marriages = {(m["a"], m["b"]): m["quote"] for m in raw["marriages"]}
    for pair in facts["married"]:
        assert pair["quote"] == marriages[pair["a"], pair["b"]]
    holdings = {(h["person"], h["tract"]): h["quote"] for h in raw["holdings"]}
    for held in facts["held"]:
        assert held["quote"] == holdings[held["person"], held["tract"]]
    for tract in facts["tracts"]:
        assert tract["quote"] in [h["quote"] for h in raw["holdings"] if h["tract"] == tract["id"]]


def test_export_refuses_a_sentence_removed_from_the_opinion(tmp_path: Path) -> None:
    raw = load_family(REPO_ROOT / "families/reed-v-norman.json")
    manifest = json.loads((REPO_ROOT / "sources/manifest.json").read_text())
    source = next(s for s in manifest["sources"] if s["id"] == raw["opinion"]["source"])
    path = tmp_path / source["path"]
    path.parent.mkdir(parents=True)
    sentence = raw["children"][0]["quote"]
    original = (REPO_ROOT / source["path"]).read_bytes()
    assert sentence.encode() in original
    path.write_bytes(original.replace(sentence.encode(), b"Changed in this copy."))
    # Pin the edited copy so this exercises the text check after the hash check.
    source["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (tmp_path / "sources/manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(export.ExportError) as caught:
        export.render(raw, load_rules(), root=tmp_path)
    assert raw["id"] in str(caught.value)
    message = next(line for line in str(caught.value).splitlines() if "children[0]" in line)
    assert "children[0] (jc-reed, jj-reed)" in message
    assert "not found verbatim" in message and sentence in message


def test_a_person_known_only_from_a_child_link_carries_that_quote() -> None:
    raw = load_family(REPO_ROOT / "families/bell-v-carter.json")
    facts = export.build(raw, load_rules())["facts"]
    person = next(p for p in facts["people"] if p["id"] == "carter-child-3")
    link = next(c for c in raw["children"] if c["child"] == person["id"])
    assert person["evidence"] == {}
    assert person["quote"] == link["quote"]


def test_simultaneous_death_export_keeps_the_pair_and_its_quote() -> None:
    # Use the overlapping dates from the family loader's simultaneous-death test.
    raw = load_family(REPO_ROOT / "families/reed-v-norman.json")
    a, b = "rachel-norman-reed", "elizabeth-norman-reed"
    people = {p["id"]: p for p in raw["people"]}
    people[b]["died"] = people[a]["died"]
    sentence = people[a]["evidence"]["died"][0]
    raw["simultaneous_deaths"] = [{"people": [a, b], "quote": sentence}]
    rows = export.build(raw, load_rules())["facts"]["died_with"]
    assert rows == [{"a": a, "b": b, "quote": sentence, "cite": raw["opinion"]["cite"]}]


def test_export_refuses_unchecked_evidence_even_on_an_unknown_date() -> None:
    raw = load_family(REPO_ROOT / "families/reed-v-norman.json")
    person = next(p for p in raw["people"] if p["id"] == "jj-reed")
    assert person["born"] is None
    sentence = "This line is absent from the opinion."
    person["evidence"]["born"] = [sentence]
    with pytest.raises(export.ExportError) as caught:
        export.build(raw, load_rules())
    assert "jj-reed.born" in str(caught.value) and sentence in str(caught.value)


def test_export_checks_the_opinion_cite_against_the_manifest() -> None:
    raw = load_family(REPO_ROOT / "families/reed-v-norman.json")
    raw["opinion"]["cite"] = "Wrong citation"
    with pytest.raises(export.ExportError, match=r"reed-v-norman.*opinion.cite"):
        export.build(raw, load_rules())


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


@cache
def release_results() -> dict[str, Any]:
    release: dict[str, Any] = json.loads(
        (REPO_ROOT / "results" / "check-opinions-release.json").read_text(encoding="utf-8")
    )
    return release


def results_family(family_id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(f for f in release_results()["families"] if f["id"] == family_id)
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


@pytest.mark.parametrize("raw", FAMILIES, ids=lambda r: r["id"])
def test_each_settled_death_carries_the_engines_assumptions(raw: dict[str, Any]) -> None:
    """The worksheets print what a share assumed. Python is the source: each settled death in
    the export carries the engine's assumption lines, in the engine's order."""
    doc = committed(raw["id"])
    graph = build_graph(raw, load_rules(), development=False)
    try:
        settled = {p: r for p, r in export.settle_in_order(graph, raw) if isinstance(r, Settlement)}
    finally:
        graph.close()
    for death in doc["deaths"]:
        if death["settled"]:
            assert death["assumptions"] == list(settled[death["person"]].assumptions), death
        else:
            assert "assumptions" not in death, death
    if raw["id"] == "reed-v-norman":
        lines = [a for d in doc["deaths"] for a in d["assumptions"]]
        assert any("birth date is not recorded" in a for a in lines)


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
