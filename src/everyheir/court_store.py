"""data/court-families.rl: all nine court families in one store, so one query can answer across
them (cypher/court/eras_across_families.cypher).

Every family file's people, links and holdings go into one graph, and then each family's deaths
are settled in its file's order, as its own export settles them. Two families sharing a person or
tract id can't share one graph (a tract would merge, a person is refused), so the build refuses
that before it starts, and a family id used twice too. Each family's land and people
form their own part of the graph, so the store answers each family exactly as that family's
export does. The check proves it: each family's deaths, refusal codes included, match its export,
and so do its owners at every as-of date.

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


def shared_ids(families: list[dict[str, Any]]) -> list[str]:
    """Each family id used twice, and each person or tract id two families both use. In one graph
    a repeated tract merges and a repeated person is refused as duplicate_person."""
    found: list[str] = []
    people: dict[str, str] = {}
    tracts: dict[str, str] = {}
    seen: set[str] = set()
    for raw in families:
        family = str(raw["id"])
        if family in seen:
            found.append(f"family id {family!r} is used twice")
        seen.add(family)
        ids = [("person", str(p["id"]), people) for p in raw["people"]]
        ids += [("tract", t, tracts) for t in sorted({str(h["tract"]) for h in raw["holdings"]})]
        for kind, id, first in ids:
            owner = first.setdefault(id, family)
            if owner != family:
                found.append(f"{kind} {id!r} is in both {owner} and {family}")
    return found


def build_folder(
    families: list[dict[str, Any]], book: RuleBook, path: Path
) -> dict[str, list[dict[str, Any]]]:
    """Enter every family into one new folder store, then settle each family's deaths. Returns
    each family's deaths as its export records them, refusal codes included."""
    if shared := shared_ids(families):
        raise store.StoreError("the court families can't share one store: " + "; ".join(shared))
    graph = Graph.new(book=book, path=path)
    try:
        for raw in families:
            enter(graph, raw)
        settled = {raw["id"]: export.replay(graph, raw) for raw in families}
        graph.flush()
    finally:
        graph.close()
    return settled


def replay_problems(
    settled: dict[str, list[dict[str, Any]]],
    docs: list[dict[str, Any]],
    families: list[dict[str, Any]],
) -> list[str]:
    """How a build's replayed deaths differ from the exports: no family at all, a family with no
    export or an export with no family, or a family whose deaths, refusal codes included,
    differ."""
    if not families:
        return ["holds no court family"]
    ids = sorted(str(raw["id"]) for raw in families)
    exported = sorted(str(doc["family_id"]) for doc in docs)
    found = [f"{id} has no export" for id in sorted(set(ids) - set(exported))]
    found += [f"the export {id} has no family" for id in sorted(set(exported) - set(ids))]
    if len(exported) != len(set(exported)):
        found.append("an export is given twice")
    found += [
        f"settles {doc['family_id']} differently from its export"
        for doc in docs
        if settled.get(str(doc["family_id"])) != doc["deaths"]
    ]
    return found


def build(
    families: list[dict[str, Any]], book: RuleBook, dest: Path, docs: list[dict[str, Any]]
) -> None:
    """Write the court families' store to dest, one .rl file. Nothing is written when the build
    settles some family differently from its export."""
    cli = store._new_rl(dest)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "store"
        settled = build_folder(families, book, folder)
        if found := replay_problems(settled, docs, families):
            raise store.StoreError("the court families' store " + "; ".join(found))
        store._clone(folder, dest, cli)


def problems(
    path: Path,
    docs: list[dict[str, Any]],
    families: list[dict[str, Any]] | None = None,
    book: RuleBook | None = None,
) -> list[str]:
    """Why the store is not current: for some family, its owners at an as-of date differ from
    that family's export, or, given the families and the rules, a rebuild settles some family's
    deaths differently from its export (a refusal too, which leaves the graph as it was), or the
    store holds other nodes, relationships, constraints or ontology than that rebuild."""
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
            settled = build_folder(families, book, Path(tmp) / "store")
            found += [
                f"{store.shown(path)} {line}" for line in replay_problems(settled, docs, families)
            ]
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
    build(families, book, built, docs)
    return built
