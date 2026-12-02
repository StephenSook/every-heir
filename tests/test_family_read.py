"""cypher/family.cypher is the one read of a family's people and links that every client
shows (the parent picker and the worksheet), in a fixed order."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from everyheir import families as fam
from everyheir.cypher import query
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT, load_rules
from test_wire_parity import through_cli

REED = REPO_ROOT / "families" / "reed-v-norman.json"


def reed() -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(REED.read_text(encoding="utf-8"))
    return raw


def person_row(p: dict[str, Any]) -> dict[str, Any]:
    born = fam.date_range(p.get("born"))
    died = fam.date_range(p.get("died"))
    return {
        "id": p["id"],
        "name": p["name"],
        "sex": p.get("sex"),
        "born_from": born[0] if born else None,
        "born_to": born[1] if born else None,
        "died_from": died[0] if died else None,
        "died_to": died[1] if died else None,
        "alive_on": date.fromisoformat(p["alive_on"]) if p.get("alive_on") else None,
        "spouse_election": p.get("spouse_election"),
    }


def expected(raw: dict[str, Any]) -> dict[str, Any]:
    children = [{"child": c["child"], "parent": c["parent"]} for c in raw["children"]]
    marriages = [{"a": m["a"], "b": m["b"]} for m in raw["marriages"]]
    return {
        "people": [person_row(p) for p in sorted(raw["people"], key=lambda p: p["id"])],
        "children": sorted(children, key=lambda c: (c["parent"], c["child"])),
        "marriages": sorted(marriages, key=lambda m: (m["a"], m["b"])),
        "simultaneous": [],
    }


def test_the_family_read_returns_every_person_and_link_in_a_fixed_order() -> None:
    raw = reed()
    (row,) = fam.build_graph(raw, load_rules(), development=True).query(query("family"))
    assert row == expected(raw)
    assert len(row["people"]) == 11 and len(row["children"]) >= 8 and row["marriages"]


def test_the_family_read_carries_simultaneous_pairs() -> None:
    g = Graph.new(development=True)
    died = (date(2010, 5, 1), date(2010, 5, 1))
    g.add_person("x", "decedent", died=died)
    g.add_person("c", "child", died=died)
    g.add_child("c", "x")
    g.add_simultaneous_death("x", "c")
    (row,) = g.query(query("family"))
    assert row["simultaneous"] == [{"a": "x", "b": "c"}]
    assert row["children"] == [{"child": "c", "parent": "x"}]


def test_the_family_read_is_the_same_through_the_cli(tmp_path: Path) -> None:
    path = tmp_path / "store"
    g = fam.build_graph(reed(), load_rules(), development=True, path=path)
    python = json.loads(json.dumps(g.query(query("family")), default=str))
    g.flush()
    g.close()
    assert through_cli(path, "family", {}) == python
