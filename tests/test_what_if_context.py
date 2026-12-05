"""cypher/what_if_death_context.cypher: death_context with the era chosen by id, the era a what-if
question names. It returns the same fields, so a client settles a named-era question with the
same code as a real death, and vectors/what-if-era.json pins its output and the answer for three
questions about one court death."""

from __future__ import annotations

import json
from typing import Any

from everyheir import what_if_vectors
from everyheir.cypher import query
from everyheir.families import build_graph, family_paths, load_family
from everyheir.rules import REPO_ROOT, load_rules


def reed() -> Any:
    path = next(p for p in family_paths(REPO_ROOT) if p.stem == "reed-v-norman")
    return build_graph(load_family(path, REPO_ROOT), load_rules())


def test_the_named_era_comes_back_whatever_the_death_date() -> None:
    graph = reed()
    try:
        (named,) = graph.query(
            query("what_if_death_context"), x="jj-reed", era="ga-1969-widow-takes"
        )
        (real,) = graph.query(query("death_context"), x="jj-reed")
    finally:
        graph.close()
    assert [e["id"] for e in named["eras"]] == ["ga-1969-widow-takes"]
    assert [e["id"] for e in real["eras"]] == ["ga-1863-widow-elects"]
    assert named.keys() == real.keys()
    assert named["eras"][0].keys() == real["eras"][0].keys()
    assert {k: v for k, v in named.items() if k != "eras"} == {
        k: v for k, v in real.items() if k != "eras"
    }


def test_an_era_id_that_isnt_there_gives_no_era() -> None:
    graph = reed()
    try:
        (row,) = graph.query(query("what_if_death_context"), x="jj-reed", era="no-such-era")
    finally:
        graph.close()
    assert row["eras"] == []


def test_the_what_if_engine_reads_the_named_era_from_this_query() -> None:
    graph = reed()
    try:
        answer = graph.what_if(death="jj-reed", era="ga-1969-widow-takes")
    finally:
        graph.close()
    ((settled,),) = [s.settlements for s in answer.scenarios]
    assert settled.value.era_id == "ga-1969-widow-takes"
    assert {(s.heir, s.num, s.den) for s in settled.value.shares} == {
        ("rachel-norman-reed", 1, 2),
        ("jc-reed", 1, 2),
    }


def test_the_vector_file_is_a_fresh_build() -> None:
    assert what_if_vectors.OUT.read_text(encoding="utf-8") == what_if_vectors.render(load_rules())


def test_the_vectors_cover_a_settle_a_refusal_and_an_unknown_era() -> None:
    doc = json.loads(what_if_vectors.OUT.read_text(encoding="utf-8"))
    answers = {v["era"]: v["answer"] for v in doc["vectors"]}
    assert answers["ga-1969-widow-takes"]["settled"]
    assert answers["ga-1968-gap"]["codes"] == ["rule_date_disputed"]
    assert answers["no-such-era"]["codes"] == ["no_era"]
    assert all(v["context"]["id"] == "jj-reed" for v in doc["vectors"])
