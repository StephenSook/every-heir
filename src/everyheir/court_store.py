"""data/court-families.rl: all nine court families in one store, so one query can answer across
them (cypher/court/eras_across_families.cypher).

Every family file's people, links and holdings go into one graph, and then each family's deaths
are settled in its file's order, as its own export settles them. No person or tract id is shared
between two families, and each family's land and people form their own part of the graph, so the
store answers each family exactly as that family's export does. The check proves it at every
as-of date.

Like data/every-heir.rl it is built as a folder store and copied into one .rl file with
`relate clone`, it is pinned in data/MANIFEST.sha256 as built, and a rebuild check compares what
it holds, never its bytes. This module is outside the engine digest: no settlement reads it.
"""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from everyheir import export, store
from everyheir.engine import Graph
from everyheir.families import date_range
from everyheir.rules import REPO_ROOT, RuleBook

COURT_STORE = REPO_ROOT / "data" / "court-families.rl"


def enter(graph: Graph, raw: dict[str, Any]) -> None:
    """Enter one checked family into a graph that may already hold others, the way
    families.build_graph enters it into a new one. Nothing is settled yet."""
    for person in raw["people"]:
        graph.add_person(
            person["id"],
            person["name"],
            born=date_range(person.get("born")),
            died=date_range(person.get("died")),
            alive_on=date.fromisoformat(person["alive_on"]) if person.get("alive_on") else None,
            sex=person.get("sex"),
            spouse_election=person.get("spouse_election"),
        )
    for link in raw["children"]:
        graph.add_child(link["child"], link["parent"])
    for link in raw["marriages"]:
        graph.add_marriage(link["a"], link["b"])
    for pair in raw.get("simultaneous_deaths") or []:
        graph.add_simultaneous_death(*pair["people"])
    for holding in raw["holdings"]:
        num, den = holding["share"]
        graph.add_holding(holding["person"], holding["tract"], holding["tract_name"], num, den)


def build_folder(families: list[dict[str, Any]], book: RuleBook, path: Path) -> None:
    """Enter every family into one new folder store, then settle each family's deaths."""
    graph = Graph.new(book=book, path=path)
    try:
        for raw in families:
            enter(graph, raw)
        for raw in families:
            export.replay(graph, raw)
        graph.flush()
    finally:
        graph.close()


def build(families: list[dict[str, Any]], book: RuleBook, dest: Path) -> None:
    """Write the court families' store to dest, one .rl file."""
    cli = store._new_rl(dest)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "store"
        build_folder(families, book, folder)
        store._clone(folder, dest, cli)


def problems(
    path: Path,
    docs: list[dict[str, Any]],
    families: list[dict[str, Any]] | None = None,
    book: RuleBook | None = None,
) -> list[str]:
    """Why the store is not current: for some family, its owners at an as-of date differ from
    that family's export, or, given the families and the rules, it holds other nodes,
    relationships, constraints or ontology than a rebuild."""
    if not path.is_file():
        return [store.missing(path)]
    found = [
        f"{store.shown(path)} holds other owners for {doc['family_id']} on {asof} than its export"
        for doc in docs
        for asof, rows in store.holdings(path, doc).items()
        if rows != doc["expected"][asof]
    ]
    if families is not None and book is not None:
        with tempfile.TemporaryDirectory() as tmp:
            build_folder(families, book, Path(tmp) / "store")
            found += store._differences(Path(tmp) / "store", path, store.shown(path))
    return found


def stage_if_stale(
    path: Path,
    families: list[dict[str, Any]],
    book: RuleBook,
    docs: list[dict[str, Any]],
    stage: Path,
) -> Path | None:
    """Build a new store into `stage` only when the one at `path` is not current."""
    if not problems(path, docs, families, book):
        return None
    built = stage / path.name
    build(families, book, built)
    return built
