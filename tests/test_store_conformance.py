"""Each committed store conforms to the ontology it carries in-band. Every node has one label the
ontology names. Every relationship joins the labels the ontology gives its type. Every property is
one the ontology declares, of its declared type, and every property it says must exist is there.
Keys are unique. Every PASSED_TO names a rule its decedent was settled under and a quote that
rule holds. The dates agree too: each share passes at the death it records, to someone who
outlived that death, so every path of shares runs forward in time."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import relate

from everyheir import store
from everyheir.cypher import query
from everyheir.rules import REPO_ROOT

STORES = [REPO_ROOT / "data" / "every-heir.rl", REPO_ROOT / "data" / "rules-only.rl"]


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _scalar(raw: str) -> Any:
    raw = raw.strip()
    if raw.startswith('"'):
        return json.loads(raw)
    if raw in ("true", "false"):
        return raw == "true"
    assert raw and raw[0] not in "[{>|&*!", f"a YAML form this reader doesn't take: {raw!r}"
    return raw


def _block(lines: list[str], i: int, indent: int) -> tuple[Any, int]:
    if lines[i].lstrip().startswith("- "):
        items = []
        while i < len(lines) and _indent(lines[i]) == indent and lines[i].lstrip().startswith("- "):
            items.append(_scalar(lines[i].lstrip()[2:]))
            i += 1
        return items, i
    mapping: dict[str, Any] = {}
    while i < len(lines) and _indent(lines[i]) == indent:
        key, colon, rest = lines[i].strip().partition(":")
        assert colon and key, lines[i]
        i += 1
        if rest.strip():
            mapping[key] = _scalar(rest)
        else:
            assert i < len(lines) and _indent(lines[i]) > indent, f"{key} has no value"
            mapping[key], i = _block(lines, i, _indent(lines[i]))
    return mapping, i


def parse_ontology(text: str) -> dict[str, Any]:
    """The block-style YAML db.ontology.get() returns: mappings, lists of plain values and one-line
    scalars. Anything else fails here, so a format change can't pass unread."""
    lines = [line for line in text.splitlines() if line.strip() and line.strip() != "---"]
    value, end = _block(lines, 0, 0)
    assert end == len(lines)
    assert isinstance(value, dict)
    return value


def _required(entry: dict[str, Any]) -> set[str]:
    return {
        name
        for constraint in entry.get("constraints", {}).values()
        if constraint["type"] in ("KEY", "EXISTS")
        for name in constraint["properties"]
    }


def _keys(entry: dict[str, Any]) -> set[str]:
    return {
        name
        for constraint in entry.get("constraints", {}).values()
        if constraint["type"] == "KEY"
        for name in constraint["properties"]
    }


def _fits(value: Any, kind: str) -> bool:
    if kind.startswith("LIST<") and kind.endswith(">"):
        return isinstance(value, list) and all(_fits(item, kind[5:-1]) for item in value)
    checks = {
        "STRING": lambda v: isinstance(v, str),
        "DATE": lambda v: isinstance(v, date),
        "BOOLEAN": lambda v: isinstance(v, bool),
        "INTEGER": lambda v: isinstance(v, int) and not isinstance(v, bool),
    }
    return checks[kind](value)


def read(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    db = relate.Database(str(path), read_only=True)
    try:
        nodes = db.execute(query("store_nodes")).data
        rels = db.execute(
            "MATCH (a)-[r]->(b) RETURN type(r) AS type, labels(a) AS start_labels, a.id AS start,"
            " labels(b) AS end_labels, b.id AS end, properties(r) AS props"
        ).data
    finally:
        db.close()
    return parse_ontology(store.ontology(path)), nodes, rels


def test_the_reader_takes_the_ontology_and_finds_every_entry() -> None:
    ontology = parse_ontology(store.ontology(STORES[0]))
    assert set(ontology["nodes"]) == {"Person", "Tract", "Rule", "SurvivorshipRule", "Quote"}
    assert set(ontology["relationships"]) == {
        "CHILD_OF",
        "MARRIED",
        "DIED_WITH",
        "HELD",
        "PASSED_TO",
        "SETTLED_UNDER",
        "QUOTES",
        "STATED_BY",
    }
    assert _required(ontology["nodes"]["Person"]) == {"id", "name"}
    assert _required(ontology["relationships"]["PASSED_TO"]) == {
        "num",
        "den",
        "rule",
        "quote",
        "died_from",
        "died_to",
    }
    assert ontology["nodes"]["Rule"]["properties"]["problems"]["type"] == "LIST<STRING>"


def conformance_problems(path: Path) -> list[str]:
    """Every way the store at path departs from the ontology it carries."""
    ontology, nodes, rels = read(path)
    problems: list[str] = [] if nodes else [f"{path.name} holds no nodes"]
    seen_keys: set[tuple[str, str, Any]] = set()
    for node in nodes:
        labels, props = node["labels"], node["props"]
        if len(labels) != 1 or labels[0] not in ontology["nodes"]:
            problems.append(f"node {props.get('id')} has labels {labels}")
            continue
        entry = ontology["nodes"][labels[0]]
        declared = entry["properties"]
        where = f"{labels[0]} {props.get('id')}"
        problems += [
            f"{where} has undeclared {name}" for name in sorted(set(props) - set(declared))
        ]
        problems += [f"{where} lacks {name}" for name in sorted(_required(entry) - set(props))]
        problems += [
            f"{where} {name} isn't {declared[name]['type']}"
            for name, value in props.items()
            if name in declared and not _fits(value, declared[name]["type"])
        ]
        for name in _keys(entry):
            key = (labels[0], name, props.get(name))
            if key in seen_keys:
                problems.append(f"{where} repeats key {name}")
            seen_keys.add(key)
    for rel in rels:
        entry = ontology["relationships"].get(rel["type"])
        where = f"{rel['type']} {rel['start']} -> {rel['end']}"
        if entry is None:
            problems.append(f"{where} isn't in the ontology")
            continue
        if rel["start_labels"] != [entry["from"]["node"]] or rel["end_labels"] != [
            entry["to"]["node"]
        ]:
            problems.append(f"{where} joins {rel['start_labels']} to {rel['end_labels']}")
        declared = entry.get("properties", {})
        props = rel["props"]
        problems += [
            f"{where} has undeclared {name}" for name in sorted(set(props) - set(declared))
        ]
        problems += [f"{where} lacks {name}" for name in sorted(_required(entry) - set(props))]
        problems += [
            f"{where} {name} isn't {declared[name]['type']}"
            for name, value in props.items()
            if name in declared and not _fits(value, declared[name]["type"])
        ]
    return problems


def date_problems(path: Path) -> list[str]:
    """Every share that names no rule or quote of its decedent's, records another death than its
    decedent's, or passes to someone who didn't outlive that death."""
    _, nodes, rels = read(path)
    people = {n["props"]["id"]: n["props"] for n in nodes if "Person" in n["labels"]}
    settled = {(r["start"], r["end"]) for r in rels if r["type"] == "SETTLED_UNDER"}
    quotes = {(r["start"], r["props"]["id"]) for r in rels if r["type"] == "QUOTES"}
    problems = []
    for share in (r for r in rels if r["type"] == "PASSED_TO"):
        decedent, heir, props = people[share["start"]], people[share["end"]], share["props"]
        where = f"PASSED_TO {share['start']} -> {share['end']}"
        if (share["start"], props["rule"]) not in settled:
            problems.append(
                f"{where} names rule {props['rule']}, which its decedent wasn't settled under"
            )
        if (props["rule"], props["quote"]) not in quotes:
            problems.append(
                f"{where} names quote {props['quote']}, which {props['rule']} doesn't hold"
            )
        if (props["died_from"], props["died_to"]) != (decedent["died_from"], decedent["died_to"]):
            problems.append(f"{where} records another death than its decedent's")
        # The heir outlived the death: no death of theirs starts on or before its last day. So
        # every path of shares runs forward in time, one death after another.
        if heir.get("died_from") is not None and heir["died_from"] <= decedent["died_to"]:
            problems.append(f"{where} passes to someone who died by {decedent['died_to']}")
    return problems


@pytest.mark.parametrize("path", STORES, ids=lambda p: p.name)
def test_every_node_and_relationship_conforms_to_the_in_store_ontology(path: Path) -> None:
    assert conformance_problems(path) == []


def test_every_share_names_its_rule_and_quote_and_passes_forward_in_time() -> None:
    shares = [r for r in read(STORES[0])[2] if r["type"] == "PASSED_TO"]
    assert len(shares) == 10
    assert date_problems(STORES[0]) == []


def test_both_checks_catch_a_planted_break(tmp_path: Path) -> None:
    """A copy of the store with one break of each kind Relate's own constraints let through
    (it refuses a wrong type, a missing required property, a repeated key and a wrong endpoint
    label itself): the checks name every one."""
    copy = tmp_path / "planted.rl"
    copy.write_bytes(STORES[0].read_bytes())
    db = relate.Database(str(copy))
    try:
        db.execute("MATCH (p:Person {id: 'jc-reed'}) SET p.nickname = 'planted'")
        db.execute("MATCH (p:Person {id: 'jb-norman'}) SET p:Tract")
        db.execute(
            "MATCH (a:Person {id: 'jc-reed'}), (b:Person {id: 'dj-norman'})"
            " CREATE (a)-[:COUSIN_OF]->(b)"
        )
        # Elizabeth died in 1902, before Rachel's 1920 death.
        db.execute(
            "MATCH (r:Person {id: 'rachel-norman-reed'}), (e:Person {id: 'elizabeth-norman-reed'})"
            " CREATE (r)-[:PASSED_TO {num: 1, den: 8, rule: 'ga-1863-widow-elects',"
            " quote: 'no-such-quote', died_from: r.died_from, died_to: r.died_to}]->(e)"
        )
    finally:
        db.close()
    # The extra label also breaks both relationships that touch that person.
    assert sorted(conformance_problems(copy)) == [
        "CHILD_OF jb-norman -> rachel-norman-reed joins ['Person', 'Tract'] to ['Person']",
        "COUSIN_OF jc-reed -> dj-norman isn't in the ontology",
        "PASSED_TO rachel-norman-reed -> jb-norman joins ['Person'] to ['Person', 'Tract']",
        "Person jc-reed has undeclared nickname",
        "node jb-norman has labels ['Person', 'Tract']",
    ]
    assert date_problems(copy) == [
        "PASSED_TO rachel-norman-reed -> elizabeth-norman-reed names quote no-such-quote,"
        " which ga-1863-widow-elects doesn't hold",
        "PASSED_TO rachel-norman-reed -> elizabeth-norman-reed passes to someone who died by"
        " 1920-12-31",
    ]
