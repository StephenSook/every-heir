"""The graph's schema is ontology/every-heir.yaml, set and applied with relate-db 1.5.0's
db.ontology procedures. It travels inside every store, so every client enforces it."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import relate

from everyheir import court_check as cc
from everyheir.cypher import ONTOLOGY, query
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT


def parsed(path: Path = ONTOLOGY) -> dict[str, Any]:
    """The ontology as Relate itself reads it, so these tests share Relate's parser."""
    db = relate.Database(":memory:", preview="ontology")
    db.execute(query("ontology_set"), {"ontology": path.read_text(encoding="utf-8")})
    out: dict[str, Any] = json.loads(db.execute("CALL db.ontology.get('json')").data[0]["ontology"])
    return out


DOC = parsed()
# The court families' store adds each family's court opinion under its own ontology. Only the
# Cypher that enters or reads those opinions names what it adds.
COURT_DOC = parsed(REPO_ROOT / "ontology" / "court-families.yaml")
OPINION_NAMES = {"Opinion", "CONCERNS", "FOUND"}
KINDS = {
    "NODE_KEY",
    "NODE_PROPERTY_EXISTENCE",
    "NODE_PROPERTY_TYPE",
    "RELATIONSHIP_PROPERTY_EXISTENCE",
    "RELATIONSHIP_PROPERTY_TYPE",
    "RELATIONSHIP_SOURCE_LABEL",
    "RELATIONSHIP_TARGET_LABEL",
}


def test_the_schema_cypher_file_is_gone_and_the_ontology_is_committed() -> None:
    assert not (REPO_ROOT / "cypher" / "schema.cypher").exists()
    assert ONTOLOGY == REPO_ROOT / "ontology" / "every-heir.yaml"
    assert DOC["id"] == "every-heir" and DOC["nodes"]["Rule"]["labels"]["identifier"] == "Rule"


def test_a_new_graph_applies_the_ontology_and_keeps_the_apply_row() -> None:
    row = Graph.new(development=True).applied
    assert row is not None
    assert row["ontology"] == "Every Heir"
    assert row["constraintsCreated"] == 100 and row["constraintsDropped"] == 0
    assert row["skipped"] and all(
        re.match(r"(aliases?|description) on ", s) for s in row["skipped"]
    ), row["skipped"]


def test_the_applied_constraints_cover_every_kind() -> None:
    g = Graph.new(development=True)
    kinds = {r["type"] for r in g.query("SHOW CONSTRAINTS YIELD type RETURN type")}
    assert kinds == KINDS


def refused(g: Graph, cypher: str) -> str:
    with pytest.raises(relate.RelateNativeError) as error:
        g.query(cypher)
    return str(error.value)


def test_one_bad_write_of_each_kind_is_refused() -> None:
    bad = {
        "NODE_KEY": "CREATE (:Tract {id: 't', name: 'a'}), (:Tract {id: 't', name: 'b'})",
        "NODE_PROPERTY_EXISTENCE": "CREATE (:Person {id: 'p'})",
        "NODE_PROPERTY_TYPE": "CREATE (:Person {id: 'p', name: 'n', born_from: '1900'})",
        "RELATIONSHIP_PROPERTY_EXISTENCE": (
            "CREATE (:Person {id: 'p', name: 'n'})-[:HELD {num: 1}]->(:Tract {id: 't', name: 'a'})"
        ),
        "RELATIONSHIP_PROPERTY_TYPE": (
            "CREATE (:Person {id: 'p', name: 'n'})-[:HELD {num: '1', den: 2}]->"
            "(:Tract {id: 't', name: 'a'})"
        ),
        "RELATIONSHIP_SOURCE_LABEL": (
            "CREATE (:Person {id: 'p', name: 'n'})-[:QUOTES {id: 'q'}]->"
            "(:Quote {id: 'qq', text: 't', url: 'u', sha256: 's'})"
        ),
        "RELATIONSHIP_TARGET_LABEL": (
            "CREATE (:Person {id: 'p', name: 'n'})-[:SETTLED_UNDER]->(:Person {id: 'r', name: 'm'})"
        ),
    }
    assert set(bad) == KINDS
    for kind, cypher in bad.items():
        assert "ConstraintValidationFailed" in refused(Graph.new(development=True), cypher), kind


def test_applying_over_bad_data_is_refused_and_names_the_element() -> None:
    db = relate.Database(":memory:", preview="ontology")
    db.execute("CREATE (:Person {id: 'p'})")
    db.execute(query("ontology_set"), {"ontology": ONTOLOGY.read_text(encoding="utf-8")})
    with pytest.raises(relate.RelateNativeError, match=r"violated by element `[^`]+`"):
        db.execute(query("ontology_apply"))


def cypher_names(opinions: bool = False) -> tuple[set[str], set[str], set[tuple[str, str]]]:
    """Labels, relationship types and (element, property) pairs the Cypher files use. A
    variable's element comes from its pattern, (v:Label) or [v:TYPE], in the same file. Every
    file runs under ontology/every-heir.yaml, cypher/court/ and cypher/questions/ too, except
    the ones that name a court opinion, which run on the court families' store under
    ontology/court-families.yaml: those are read only when `opinions` is set."""
    labels: set[str] = set()
    types: set[str] = set()
    props: set[tuple[str, str]] = set()
    for path in sorted((REPO_ROOT / "cypher").rglob("*.cypher")):
        names_opinion = any(f":{name}" in path.read_text() for name in OPINION_NAMES)
        if names_opinion != opinions:
            continue
        text = "\n".join(line.split("//", 1)[0] for line in path.read_text().splitlines())
        found_labels = re.findall(r"\(\s*\w*\s*:\s*([A-Z]\w*)", text)
        found_types = re.findall(r"\[\s*\w*\s*:\s*([A-Z][A-Z_]*)", text)
        labels |= set(found_labels)
        types |= set(found_types)
        bound = dict(re.findall(r"\(\s*(\w+)\s*:\s*([A-Z]\w*)", text))
        bound |= dict(re.findall(r"\[\s*(\w+)\s*:\s*([A-Z][A-Z_]*)", text))
        for element, body in re.findall(r"[(\[]\s*\w*\s*:\s*([A-Z]\w*)\s*\{([^}]*)\}", text):
            props |= {(element, k) for k in re.findall(r"(\w+)\s*:", body)}
        for var, prop in re.findall(r"(?<![\w$.])(\w+)\.(\w+)", text):
            if var in bound:
                props.add((bound[var], prop))
        for var, body in re.findall(r"(?<![\w$.])(\w+)\s*\{(\s*\.[^}]*)\}", text):
            if var in bound:
                items = re.findall(r"(?:^|,)\s*\.(\w+)", body)
                props |= {(bound[var], p) for p in items}
    return labels, types, props


def ontology_names(doc: dict[str, Any] = DOC) -> tuple[set[str], set[str], set[tuple[str, str]]]:
    labels = {n["labels"]["identifier"] for n in doc["nodes"].values()}
    types = {r["type"] for r in doc["relationships"].values()}
    props = {
        (n["labels"]["identifier"], p)
        for n in doc["nodes"].values()
        for p in n.get("properties") or {}
    }
    props |= {
        (r["type"], p) for r in doc["relationships"].values() for p in r.get("properties") or {}
    }
    return labels, types, props


def test_every_name_the_cypher_uses_is_in_the_ontology_and_the_reverse() -> None:
    used, declared = cypher_names(), ontology_names()
    assert len(used[2]) >= 40, "the scan found too few properties to be reading the files"
    pairs: list[tuple[str, set[Any], set[Any]]] = [
        ("labels", used[0], declared[0]),
        ("types", used[1], declared[1]),
        ("properties", used[2], declared[2]),
    ]
    for kind, u, d in pairs:
        assert u - d == set(), f"{kind} the Cypher uses but the ontology lacks"
        assert d - u == set(), f"{kind} the ontology declares but no Cypher uses"


def test_the_court_opinion_cypher_names_only_what_the_court_ontology_adds_and_uses_all_of_it() -> (
    None
):
    """The opinion files may name anything ontology/court-families.yaml declares, and every
    name it adds to ontology/every-heir.yaml is one they use."""
    used, court, base = cypher_names(opinions=True), ontology_names(COURT_DOC), ontology_names()
    assert used[0] & OPINION_NAMES and used[1] & OPINION_NAMES
    labels: tuple[set[str], set[str], set[str]] = (used[0], court[0], base[0])
    types: tuple[set[str], set[str], set[str]] = (used[1], court[1], base[1])
    for kind, (u, c, b) in (("labels", labels), ("types", types)):
        assert u - c == set(), f"{kind} the opinion Cypher uses but the court ontology lacks"
        assert (c - b) - u == set(), f"{kind} the court ontology adds but no opinion Cypher uses"
    assert used[2] - court[2] == set(), (
        "properties the opinion Cypher uses but the court ontology lacks"
    )
    assert (court[2] - base[2]) - used[2] == set(), (
        "properties the court ontology adds but no opinion Cypher uses"
    )


OPEN_AND_READ = (
    "import relate, sys\n"
    "db = relate.Database(sys.argv[1], read_only=True)\n"
    "print(db.execute('CALL db.ontology.get()').data[0]['ontology'])\n"
)


def clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"}


def test_a_store_opens_with_the_ontology_enabled_and_no_environment_variable(
    tmp_path: Path,
) -> None:
    path = tmp_path / "store"
    g = Graph.new(path=path, development=True)
    g.flush()
    g.close()
    assert "RELATE_PREVIEW" not in clean_env()
    run = subprocess.run(
        [sys.executable, "-I", "-c", OPEN_AND_READ, str(path)],
        capture_output=True,
        text=True,
        env=clean_env(),
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    assert "id: every-heir" in run.stdout
    copy = tmp_path / "copy"
    shutil.copytree(path, copy)
    script = (
        "import relate, sys\n"
        "db = relate.Database(sys.argv[1])\n"
        "db.execute(\"CREATE (:Person {id: 'p'})\")\n"
    )
    run = subprocess.run(
        [sys.executable, "-I", "-c", script, str(copy)],
        capture_output=True,
        text=True,
        env=clean_env(),
        timeout=60,
    )
    assert run.returncode != 0 and "ConstraintValidationFailed" in run.stderr


def test_a_store_made_in_an_existing_empty_folder_also_opens_with_no_variable(
    tmp_path: Path,
) -> None:
    path = tmp_path / "store"
    path.mkdir()
    g = Graph.new(path=path, development=True)
    g.flush()
    g.close()
    run = subprocess.run(
        [sys.executable, "-I", "-c", OPEN_AND_READ, str(path)],
        capture_output=True,
        text=True,
        env=clean_env(),
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    assert "id: every-heir" in run.stdout


def test_the_engine_digest_covers_the_ontology(tmp_path: Path) -> None:
    code = tmp_path / "code"
    for folder in ("src", "cypher", "ontology"):
        shutil.copytree(REPO_ROOT / folder, code / folder)
    before = cc.engine_sha256(code)
    with (code / "ontology" / "every-heir.yaml").open("a", encoding="utf-8") as f:
        f.write("# changed\n")
    assert cc.engine_sha256(code) != before
