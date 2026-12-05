"""data/court-families.rl holds all nine court families in one store. Each family in it answers
exactly as its own export does, its entries are the ones families.build_graph makes, and the
cross-family query cypher/court/eras_across_families.cypher returns what the nine exports add up
to."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest
import relate

from everyheir import court_store, export, store
from everyheir.cypher import query
from everyheir.engine import Graph
from everyheir.families import build_graph, family_paths, load_family
from everyheir.rules import REPO_ROOT, load_rules

STORE = court_store.COURT_STORE


def families() -> list[dict[str, Any]]:
    return [load_family(p) for p in family_paths(REPO_ROOT)]


def docs() -> list[dict[str, Any]]:
    return [
        json.loads((REPO_ROOT / "data" / "export" / f"{raw['id']}.json").read_text("utf-8"))
        for raw in families()
    ]


def read(statement: str) -> list[dict[str, Any]]:
    db = relate.Database(str(STORE), read_only=True)
    try:
        rows: list[dict[str, Any]] = db.execute(statement).data
    finally:
        db.close()
    return rows


def test_there_are_nine_court_families() -> None:
    assert len(families()) == 9


@pytest.mark.parametrize("raw", families(), ids=lambda raw: raw["id"])
def test_enter_makes_the_same_graph_as_build_graph(raw: dict[str, Any]) -> None:
    book = load_rules()
    built = build_graph(raw, book)
    entered = Graph.new(book=book)
    try:
        court_store.enter(entered, raw)
        assert export.graph_content(entered) == export.graph_content(built)
    finally:
        built.close()
        entered.close()


def test_the_store_holds_every_family_and_answers_each_as_its_export() -> None:
    assert STORE.is_file()
    people = sum(len(raw["people"]) for raw in families())
    tracts = sum(len(doc["facts"]["tracts"]) for doc in docs())
    assert read("MATCH (p:Person) RETURN count(p) AS n")[0]["n"] == people
    assert read("MATCH (t:Tract) RETURN count(t) AS n")[0]["n"] == tracts
    assert court_store.problems(STORE, docs()) == []


def expected_eras() -> dict[str, tuple[int, int]]:
    """Per era, the tracts its settled deaths sit on and how many deaths it settled, worked out
    from the nine exports: a death sits on a tract when it is the tract's holder or an heir
    down the chain of settled shares."""
    tracts: dict[str, set[str]] = defaultdict(set)
    deaths: dict[str, set[str]] = defaultdict(set)
    for doc in docs():
        heirs: dict[str, set[str]] = defaultdict(set)
        settled = [d for d in doc["deaths"] if d["settled"]]
        for death in settled:
            heirs[death["person"]] |= {share["heir"] for share in death["shares"]}
        era_of = {death["person"]: death["era"] for death in settled}
        for held in doc["facts"]["held"]:
            seen, todo = set(), [held["person"]]
            while todo:
                person = todo.pop()
                if person in seen:
                    continue
                seen.add(person)
                todo += heirs[person]
            for person in seen & era_of.keys():
                tracts[era_of[person]].add(held["tract"])
                deaths[era_of[person]].add(person)
    return {era: (len(tracts[era]), len(deaths[era])) for era in deaths}


def test_the_cross_family_query_adds_up_the_nine_exports() -> None:
    rows = read(query("court/eras_across_families"))
    got = {row["era"]: (row["tracts"], row["deaths"]) for row in rows}
    assert got == expected_eras()
    assert len(got) >= 2
    assert sum(tracts for tracts, _ in got.values()) >= 2


def test_the_cross_family_query_lists_eras_by_start_date() -> None:
    eras = json.loads((REPO_ROOT / "rules" / "georgia.json").read_text("utf-8"))["eras"]
    start = {era["id"]: era["from"] for era in eras}
    order = [row["era"] for row in read(query("court/eras_across_families"))]
    assert order == sorted(order, key=lambda era: (start[era], era))


def test_the_readme_line_prints_the_readme_block() -> None:
    from test_readme import fence_after

    readme = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    section = readme.split("### Ask across the court families", 1)[1].split("\n### ", 1)[0]
    command = fence_after(section, "One read-only line").strip()
    assert command.startswith("DO_NOT_TRACK=1 relate --database data/court-families.rl --read-only")
    printed = fence_after(section, "It prints:")
    if shutil.which("relate") is None:
        pytest.skip("The relate CLI is not on PATH. CI installs it.")
    run = subprocess.run(["bash", "-c", command], cwd=REPO_ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert run.stdout == printed


def test_each_family_settles_in_the_combined_graph_as_in_its_export(tmp_path: Path) -> None:
    """Refusal codes included: a refused death leaves the graph as it was, so only the replay's
    own record can show one was skipped."""
    settled = court_store.build_folder(families(), load_rules(), tmp_path / "store")
    assert settled == {doc["family_id"]: doc["deaths"] for doc in docs()}
    assert any(d["codes"] for deaths in settled.values() for d in deaths)


def test_a_rebuild_that_settles_a_family_differently_is_named() -> None:
    changed = docs()
    refused = next(doc for doc in changed if any(d["codes"] for d in doc["deaths"]))
    death = next(d for d in refused["deaths"] if d["codes"])
    death["codes"] = []
    found = court_store.problems(STORE, changed, families(), load_rules())
    assert (
        f"data/court-families.rl settles {refused['family_id']} differently from its export"
        in found
    )


@pytest.mark.parametrize("kind", ["tract", "person"])
def test_two_families_sharing_an_id_are_refused_before_anything_is_built(
    kind: str, tmp_path: Path
) -> None:
    first, second, *rest = families()
    if kind == "tract":
        old = second["holdings"][0]["tract"]
        for holding in second["holdings"]:
            if holding["tract"] == old:
                holding["tract"] = first["holdings"][0]["tract"]
        shared = first["holdings"][0]["tract"]
    else:
        old = second["people"][0]["id"]
        shared = first["people"][0]["id"]
        second = json.loads(json.dumps(second).replace(f'"{old}"', f'"{shared}"'))
    with pytest.raises(store.StoreError, match=f"{kind} '{shared}' is in both {first['id']} and"):
        court_store.build_folder([first, second, *rest], load_rules(), tmp_path / "store")
    assert not (tmp_path / "store").exists()


def test_a_family_with_no_export_is_named() -> None:
    without = [doc for doc in docs() if doc["family_id"] != "brittain-bros-v-davis"]
    found = court_store.problems(STORE, without, families(), load_rules())
    assert "data/court-families.rl brittain-bros-v-davis has no export" in found


def test_a_build_that_settles_a_family_differently_writes_nothing(tmp_path: Path) -> None:
    if shutil.which("relate") is None:
        pytest.skip("The relate CLI is not on PATH. CI installs it.")
    changed = docs()
    refused = next(doc for doc in changed if any(d["codes"] for d in doc["deaths"]))
    refused["deaths"] = []
    dest = tmp_path / "court.rl"
    with pytest.raises(store.StoreError, match=f"settles {refused['family_id']} differently"):
        court_store.build(families(), load_rules(), dest, changed)
    assert not dest.exists()


def test_a_family_id_used_twice_is_refused(tmp_path: Path) -> None:
    first, second, *rest = families()
    renamed = json.loads(json.dumps(second))
    renamed["id"] = first["id"]
    assert f"family id {first['id']!r} is used twice" in court_store.shared_ids([first, renamed])
    with pytest.raises(store.StoreError, match="is used twice"):
        court_store.build_folder([first, renamed, *rest], load_rules(), tmp_path / "store")
    assert not (tmp_path / "store").exists()


def test_no_families_is_a_problem_and_builds_nothing(tmp_path: Path) -> None:
    assert court_store.replay_problems({}, [], []) == ["holds no court family"]
    if shutil.which("relate") is None:
        pytest.skip("The relate CLI is not on PATH. CI installs it.")
    dest = tmp_path / "court.rl"
    with pytest.raises(store.StoreError, match="holds no court family"):
        court_store.build([], load_rules(), dest, [])
    assert not dest.exists()
