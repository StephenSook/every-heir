"""The README's two Mermaid diagrams, parsed and checked against their sources: the graph model
uses only labels, relationship types, ends and properties that ontology/every-heir.yaml defines,
and J. C. Reed's paths use only the shares data/export/reed-v-norman.json records, adding up to
the holding it expects on 1920-12-31."""

from __future__ import annotations

import json
import re
from fractions import Fraction
from typing import Any

from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "README.md"
ONTOLOGY = REPO_ROOT / "ontology" / "every-heir.yaml"
EXPORT = REPO_ROOT / "data" / "export" / "reed-v-norman.json"

NODE = re.compile(r'^  (\w+)\["([^"]+)"\]$')
EDGE = re.compile(r'^  (\w+) -- "([^"]+)" --> (\w+)$')

Diagram = tuple[dict[str, str], list[tuple[str, str, str]]]
Relationships = dict[str, tuple[str, str, set[str]]]


def blocks(readme: str) -> list[str]:
    return re.findall(r"(?ms)^```mermaid\n(.*?)^```$", readme)


def parse(block: str) -> Diagram:
    """Nodes (id to text) and edges (from, text, to). Any other line fails, so nothing in a
    diagram goes unchecked."""
    lines = block.splitlines()
    assert lines[0] == "flowchart LR", lines[0]
    nodes: dict[str, str] = {}
    edges: list[tuple[str, str, str]] = []
    for line in lines[1:]:
        if node := NODE.match(line):
            nodes[node[1]] = node[2]
        elif edge := EDGE.match(line):
            edges.append((edge[1], edge[2], edge[3]))
        else:
            raise AssertionError(f"not a node or an edge: {line!r}")
    for start, _, end in edges:
        assert start in nodes and end in nodes, (start, end)
    return nodes, edges


def ontology() -> tuple[set[str], Relationships]:
    """Node labels and each relationship type's ends and properties, read from the YAML."""
    labels: set[str] = set()
    ends: dict[str, list[str]] = {}
    properties: dict[str, set[str]] = {}
    section = key = ""
    in_properties = False
    for line in ONTOLOGY.read_text(encoding="utf-8").splitlines():
        if line in ("nodes:", "relationships:"):
            section = line[:-1]
        elif top := re.match(r"^  (\w+):$", line):
            key, in_properties = top[1], False
            if section == "relationships":
                ends[key], properties[key] = ["", ""], set()
        elif section == "nodes" and (label := re.match(r"^    label: (\w+)$", line)):
            labels.add(label[1])
        elif section == "relationships":
            if kind := re.match(r"^    type: (\w+)$", line):
                assert kind[1] == key, line
            elif end := re.match(r"^    (from|to): \{node: (\w+)\}$", line):
                ends[key][0 if end[1] == "from" else 1] = end[2]
            elif line == "    properties:":
                in_properties = True
            elif in_properties and (name := re.match(r"^      (\w+):", line)):
                properties[key].add(name[1])
    relationships = {k: (v[0], v[1], properties[k]) for k, v in ends.items()}
    # A parse that finds less than the file defines fails here instead of passing quietly.
    assert labels == {"Person", "Tract", "Rule", "SurvivorshipRule", "Quote"}, labels
    assert len(relationships) == 8 and all(a and b for a, b, _ in relationships.values())
    return labels, relationships


def model_problems(block: str) -> list[str]:
    labels, relationships = ontology()
    nodes, edges = parse(block)
    found = [f"{n}: no label {t}" for n, t in nodes.items() if t.split(":")[0] not in labels]
    for start, text, end in edges:
        kind, *props = re.split(r"[ /,]+", text)
        if kind not in relationships:
            found.append(f"no relationship {kind}")
            continue
        source, target, defined = relationships[kind]
        ends = (nodes[start].split(":")[0], nodes[end].split(":")[0])
        if ends != (source, target):
            found.append(f"{kind} drawn {ends}, defined ({source}, {target})")
        found += [f"{kind} has no property {p}" for p in props if p not in defined]
    return found


def test_the_model_uses_only_what_the_ontology_defines() -> None:
    model = blocks(README.read_text(encoding="utf-8"))[0]
    assert model_problems(model) == []
    _, edges = parse(model)
    drawn = {text.split()[0] for _, text, _ in edges}
    named = {"CHILD_OF", "MARRIED", "DIED_WITH", "HELD", "PASSED_TO", "SETTLED_UNDER"}
    assert named <= drawn, named - drawn
    assert any(text == "PASSED_TO num/den" for _, text, _ in edges)


def test_a_model_drawing_outside_the_ontology_is_caught() -> None:
    model = blocks(README.read_text(encoding="utf-8"))[0]
    for old, new in (('"CHILD_OF"', '"PARENT_OF"'), ('["Tract"]', '["Parcel"]')):
        planted = model.replace(old, new, 1)
        assert planted != model and model_problems(planted), new
    reversed_edge = re.sub(
        r"(?m)^  (\w+) -- \"SETTLED_UNDER\" --> (\w+)$", r'  \2 -- "SETTLED_UNDER" --> \1', model
    )
    assert reversed_edge != model and model_problems(reversed_edge)


def record() -> dict[str, Any]:
    family: dict[str, Any] = json.loads(EXPORT.read_text(encoding="utf-8"))
    return family


def paths_problems(block: str) -> list[str]:
    family = record()
    names = {p["name"]: p["id"] for p in family["facts"]["people"]}
    tracts = {t["name"]: t["id"] for t in family["facts"]["tracts"]}
    shares = {
        (death["person"], s["heir"]): Fraction(int(s["num"]), int(s["den"]))
        for death in family["deaths"]
        for s in death["shares"]
    }
    held = {
        (h["person"], h["tract"]): Fraction(int(h["num"]), int(h["den"]))
        for h in family["facts"]["held"]
    }
    nodes, edges = parse(block)
    ids = {n: names.get(t.split(":")[0], tracts.get(t.split(":")[0], "")) for n, t in nodes.items()}
    found = [f"{n}: {nodes[n]!r} is no one in the record" for n, i in ids.items() if not i]
    passed: dict[str, list[tuple[str, Fraction]]] = {}
    holder = ""
    for start, text, end in edges:
        kind, share = text.split(" ")
        value = Fraction(share)
        if kind == "HELD":
            holder = start
            if held.get((ids[start], ids[end])) != value:
                found.append(f"HELD {share} is not the record's")
        elif kind == "PASSED_TO":
            if shares.get((ids[start], ids[end])) != value:
                found.append(f"{nodes[start]} to {nodes[end]}: {share} is not the record's share")
            passed.setdefault(start, []).append((end, value))
        else:
            found.append(f"unexpected edge {text}")

    def walk(at: str, product: Fraction) -> list[tuple[str, Fraction]]:
        out = [(at, product)]
        for heir, value in passed.get(at, []):
            out += walk(heir, product * value)
        return out

    reached = walk(holder, Fraction(1))[1:]
    expected = {row["owner"]: row for row in family["expected"]["1920-12-31"]}
    for node, text in nodes.items():
        if ":" not in text:
            continue
        sum_text = text.split(":", 1)[1]
        terms, total = sum_text.split("=")
        drawn = sorted(Fraction(t) for t in terms.split("+"))
        walked = sorted(p for n, p in reached if n == node)
        row = expected[ids[node]]
        want = Fraction(int(row["num"]), int(row["den"]))
        if drawn != walked or sum(walked) != Fraction(total) or Fraction(total) != want:
            found.append(f"{text}: paths {walked}, expected {want}")
        if len(walked) != row["paths"]:
            found.append(f"{text}: {len(walked)} paths, expected {row['paths']}")
    return found


def test_j_c_reeds_paths_are_the_records_shares_and_add_to_five_eighths() -> None:
    paths = blocks(README.read_text(encoding="utf-8"))[1]
    assert paths_problems(paths) == []
    nodes, _ = parse(paths)
    assert "J. C. Reed: 1/2 + 1/8 = 5/8" in nodes.values()


def test_a_paths_drawing_off_the_record_is_caught() -> None:
    paths = blocks(README.read_text(encoding="utf-8"))[1]
    for old, new in (('"PASSED_TO 1/4"', '"PASSED_TO 1/3"'), ("= 5/8", "= 3/4")):
        planted = paths.replace(old, new, 1)
        assert planted != paths and paths_problems(planted), new


def test_the_readme_has_exactly_these_two_diagrams() -> None:
    assert len(blocks(README.read_text(encoding="utf-8"))) == 2
