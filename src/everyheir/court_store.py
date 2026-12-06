"""data/court-families.rl: all nine court families in one store, so one query can answer across
them (cypher/court/eras_across_families.cypher).

Every family file's people, links and holdings go into one graph, and then each family's deaths
are settled in its file's order, as its own export settles them. Two families sharing a person or
tract id can't share one graph (a tract would merge, a person is refused), so the build refuses
that before it starts, and a family id used twice too. Each family's land and people
form their own part of the graph, so the store answers each family exactly as that family's
export does. The check proves it: each family's deaths, refusal codes included, match its export,
and so do its owners at every as-of date.

Each family's court opinion is a node too: (:Opinion)-[:CONCERNS]->(:Tract), and one
(:Opinion)-[:FOUND]->(:Person) for each owner a figure names, carrying the figure's share, date,
kind and quote. They are entered after every death is settled, so nothing the engine settles
reads them, and cypher/court/court_check.cypher compares them with the engine's shares. Reed v.
Norman's figures are in its family file. The eight held-out families' figures are read from
families/held-out-answers.json through court_check.load_answers, which refuses the file unless
it matches the SHA-256 committed before the held-out run was sealed. The answers were added
after that run (commits e00c0ece, 2da54fc0, then 0d6fec78, on 2026-12-02), and this store is
the only place outside check-opinions that uses them. The store has its own ontology,
ontology/court-families.yaml: the engine's ontology/every-heir.yaml plus the Opinion node and
its two links, so the engine's ontology and digest stay as they are.

Like data/every-heir.rl it is built as a folder store and copied into one .rl file with
`relate clone`, it is pinned in data/MANIFEST.sha256 as built, and a rebuild check compares what
it holds, never its bytes. This module is outside the engine digest: no settlement reads it.
"""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from everyheir import court_check, export, store
from everyheir.cypher import ONTOLOGY, query
from everyheir.engine import Graph
from everyheir.families import date_range, expected_figures, family_paths, load_family
from everyheir.rules import REPO_ROOT, RuleBook

COURT_STORE = REPO_ROOT / "data" / "court-families.rl"
COURT_ONTOLOGY = REPO_ROOT / "ontology" / "court-families.yaml"
# What ontology/court-families.yaml adds to ontology/every-heir.yaml: its own id and name, the
# Opinion node, and its two links.
ONTOLOGY_ID = (
    "id: every-heir\nname: Every Heir\n",
    "id: every-heir-court-families\nname: Every Heir court families\n",
)
OPINION_NODE = """  Opinion:
    label: Opinion
    description: >-
      A Georgia court opinion about one family's land, in data/court-families.rl only. Its
      figures are what the court said, or what a party claimed, each owner held on a date.
    aliases: [court case, decision]
    properties:
      id: {type: STRING, key: true, description: "The family's id."}
      cite: {type: STRING, must_exist: true}
      source: {type: STRING, must_exist: true, description: "Where the opinion was read."}
      figures_from: {type: STRING, must_exist: true, description: "The file the figures come from."}
      refused_deaths:
        type: "LIST<STRING>"
        must_exist: true
        description: >-
          Each death the family's replay took (settle_listed) and didn't settle: refused, or
          after a refusal. A death listed twice can be settled once and refused once.
"""
OPINION_LINKS = """  CONCERNS:
    type: CONCERNS
    from: {node: Opinion}
    to: {node: Tract}
    description: The land the opinion is about.
  FOUND:
    type: FOUND
    from: {node: Opinion}
    to: {node: Person}
    description: >-
      One owner a figure names. The share num/den is the figure's, for all its owners together,
      on the date as_of. Never read by the engine.
    properties:
      figure:
        type: INTEGER
        must_exist: true
        description: The figure's place in the opinion's list, from 1.
      tract: {type: STRING, must_exist: true}
      num: {type: INTEGER, must_exist: true}
      den: {type: INTEGER, must_exist: true}
      as_of: {type: DATE, must_exist: true}
      figure_kind:
        type: STRING
        must_exist: true
        description: court, claim_upheld, claim or narrative.
      quote: {type: STRING, must_exist: true, description: "The opinion's own words."}
      owners: {type: "LIST<STRING>", must_exist: true, description: "Every owner the figure names."}
"""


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


def court_ontology_text() -> str:
    """ontology/court-families.yaml as it must read: ontology/every-heir.yaml with its own id and
    name, the Opinion node after the other nodes, and its two links after the other links."""
    text = ONTOLOGY.read_text(encoding="utf-8")
    old_id, new_id = ONTOLOGY_ID
    if text.count(old_id) != 1 or text.count("\nrelationships:\n") != 1:
        raise store.StoreError("ontology/every-heir.yaml no longer has the shape this file extends")
    text = text.replace(old_id, new_id).replace(
        "\nrelationships:\n", "\n" + OPINION_NODE + "relationships:\n"
    )
    return text + OPINION_LINKS


def court_figures(families: list[dict[str, Any]]) -> dict[str, tuple[str, list[dict[str, Any]]]]:
    """Each family's opinion figures and the file they come from. A family file's own expected
    block (Reed v. Norman), or the held-out answers as check-opinions loads them, checked against
    the hash committed before the held-out run. A family with neither has none."""
    on_disk = [load_family(path) for path in family_paths()]
    held_out = {raw["id"]: raw for raw in on_disk if raw["set"] == "held-out"}
    answers = court_check.load_answers(REPO_ROOT, held_out) or {}
    figures: dict[str, tuple[str, list[dict[str, Any]]]] = {}
    for raw in families:
        if raw.get("expected"):
            figures[raw["id"]] = (f"families/{raw['id']}.json", list(raw["expected"]))
        elif raw["id"] in answers:
            figures[raw["id"]] = (court_check.ANSWERS, list(answers[raw["id"]]))
    return figures


INT64 = 2**63 - 1


def opinions(
    families: list[dict[str, Any]],
    figures: dict[str, tuple[str, list[dict[str, Any]]]],
    settled: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """The Opinion nodes and their links, as cypher/court/add_*.cypher take them, with the
    deaths each family's replay took and didn't settle (from `settled`, as export.replay records
    them). A figure the
    court left open names a death, not a share, so it has no FOUND link. A share written with a
    number Relate's 64-bit integers can't hold is refused."""
    rows = []
    for raw in families:
        if raw["id"] not in figures:
            continue
        source, found = figures[raw["id"]]
        parsed = expected_figures(found)
        for n, row in enumerate(found, start=1):
            if any(not 0 < part <= INT64 for part in row.get("share") or ()):
                raise store.StoreError(
                    f"{raw['id']} figure {n}: the share {row['share']} doesn't fit Relate's"
                    " 64-bit integers"
                )
        rows.append(
            {
                "id": raw["id"],
                "cite": raw["opinion"]["cite"],
                "source": raw["opinion"]["source"],
                "figures_from": source,
                "refused_deaths": [
                    death["person"] for death in settled.get(raw["id"], []) if not death["settled"]
                ],
                "tracts": sorted({h["tract"] for h in raw["holdings"]}),
                "figures": [
                    {
                        "figure": n,
                        "tract": f.tract,
                        "num": row["share"][0],
                        "den": row["share"][1],
                        "as_of": f.as_of.isoformat(),
                        "figure_kind": f.figure_kind,
                        "quote": f.quote,
                        "owners": list(f.owners),
                    }
                    for n, (f, row) in enumerate(zip(parsed, found, strict=True), start=1)
                    if f.figure_kind != "left_open" and f.as_of is not None
                ],
            }
        )
    return rows


def _enter_opinions(graph: Graph, rows: list[dict[str, Any]]) -> None:
    """Apply the court store's own ontology, then enter each opinion, its land and its figures,
    refusing a figure whose owner the store doesn't hold or whose tract isn't the opinion's."""
    graph.query(query("ontology_set"), ontology=court_ontology_text())
    graph.query(query("ontology_apply"))
    graph.query(query("court/add_opinions"), opinions=rows)
    graph.query(query("court/add_concerns"), opinions=rows)
    graph.query(query("court/add_found"), opinions=rows)
    found = sum(len(f["owners"]) for op in rows for f in op["figures"])
    want = (len(rows), sum(len(op["tracts"]) for op in rows), found, found)
    (got,) = graph.query(query("court/opinion_counts"))
    if (got["opinions"], got["concerns"], got["found"], got["found_on_land"]) != want:
        raise store.StoreError(
            f"the court families' store took {got} of the opinions' {want} nodes and links"
        )


def build_folder(
    families: list[dict[str, Any]],
    book: RuleBook,
    path: Path,
    figures: dict[str, tuple[str, list[dict[str, Any]]]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Enter every family into one new folder store, settle each family's deaths, then enter
    each family's opinion (court_figures unless figures are given). Returns each family's deaths
    as its export records them, refusal codes included."""
    if shared := shared_ids(families):
        raise store.StoreError("the court families can't share one store: " + "; ".join(shared))
    found = court_figures(families) if figures is None else figures
    graph = Graph.new(book=book, path=path)
    try:
        for raw in families:
            enter(graph, raw)
        settled = {raw["id"]: export.replay(graph, raw) for raw in families}
        _enter_opinions(graph, opinions(families, found, settled))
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
