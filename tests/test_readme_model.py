"""The README's "What the graph models" line names every node label and relationship type the
committed store holds, and names nothing the ontology doesn't define. A judge who runs
`get_schema` on the store sees the same names the README gives."""

from __future__ import annotations

import json
import os
import re
import subprocess

from everyheir.rules import REPO_ROOT

STORE = REPO_ROOT / "data" / "every-heir.rl"
ENV = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
ENV["DO_NOT_TRACK"] = "1"


def model_line() -> str:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    (line,) = [x for x in readme.splitlines() if x.startswith("- What the graph models:")]
    return line


def stored(query: str) -> set[str]:
    run = subprocess.run(
        ["relate", "--database", str(STORE), "--read-only", "--mode", "jsonl", query],
        capture_output=True, text=True, env=ENV, timeout=120,
    )  # fmt: skip
    assert run.returncode == 0, run.stderr
    return {json.loads(row)["name"] for row in run.stdout.splitlines()}


def ontology_names() -> set[str]:
    text = (REPO_ROOT / "ontology" / "every-heir.yaml").read_text(encoding="utf-8")
    return set(re.findall(r"(?m)^  ([A-Z][A-Za-z_]*):$", text))


def test_every_label_and_type_in_the_store_is_named() -> None:
    named = set(re.findall(r"`([A-Za-z_]+)`", model_line()))
    labels = stored("MATCH (n) UNWIND labels(n) AS name RETURN DISTINCT name")
    types = stored("MATCH ()-[r]->() RETURN DISTINCT type(r) AS name")
    assert {"Person", "Quote", "STATED_BY", "PASSED_TO"} <= labels | types
    assert not (labels | types) - named


def test_every_name_in_the_line_is_in_the_ontology() -> None:
    named = set(re.findall(r"`([A-Z][A-Za-z_]+)`", model_line()))
    assert len(named) >= 12
    assert not named - ontology_names()


def test_the_line_says_when_died_with_appears() -> None:
    assert "`DIED_WITH` only when a family records no order of death" in model_line()
