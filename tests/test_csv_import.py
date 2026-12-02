"""data/csv/ holds each court family's settled graph as CSV node and relationship files, written
from data/export by scripts/write_csv.py. `relate import` builds a store from them, and that
store's holdings, read with the engine's own cypher/holdings.cypher, equal the engine's for every
court family on every date that matters: the day before each death, the last day each death could
have happened, and each date the export records. The committed store, rules and engine stay
untouched."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from everyheir import store as engine_store
from everyheir.families import load_family
from everyheir.rules import REPO_ROOT, load_rules

SCRIPT = REPO_ROOT / "scripts" / "write_csv.py"
CSV = REPO_ROOT / "data" / "csv"
EXPORTS = sorted(
    p
    for p in (REPO_ROOT / "data" / "export").glob("*.json")
    if json.loads(p.read_text()).get("facts", {}).get("people")
)
HOLDINGS = (REPO_ROOT / "cypher" / "holdings.cypher").read_text(encoding="utf-8")
# Only what a plain shell has: relate changes how it prints when it thinks an agent runs it
# (CLAUDECODE or AI_AGENT set), and CI and a judge see the plain-shell output.
ENV = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
ENV["DO_NOT_TRACK"] = "1"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("write_csv", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def wc() -> Any:
    return load()


def script(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, timeout=120
    )


def test_the_committed_csv_is_what_the_exports_give() -> None:
    run = script("--check")
    assert run.returncode == 0, run.stderr
    assert len(EXPORTS) >= 9
    assert sorted(p.name for p in CSV.iterdir()) == sorted(p.stem for p in EXPORTS)


def test_check_fails_on_a_changed_file(tmp_path: Path) -> None:
    copy = tmp_path / "csv"
    shutil.copytree(CSV, copy)
    people = copy / "reed-v-norman" / "people.csv"
    people.write_text(people.read_text().replace("J. C. Reed", "J. C. Read"))
    run = script("--check", "--out", str(copy))
    assert run.returncode == 1 and "stale" in run.stderr


def holdings(store: Path, tract: str, day: str) -> list[dict[str, Any]]:
    run = subprocess.run(
        ["relate", "--database", str(store), "--read-only", "--mode", "jsonl", "--max-rows", "0",
         "--param", f"tract={tract}", "--param", f'as_of="{day}"', HOLDINGS],
        capture_output=True, text=True, env=ENV, timeout=120,
    )  # fmt: skip
    assert run.returncode == 0, run.stderr
    return [json.loads(line) for line in run.stdout.splitlines()]


def dates(doc: dict[str, Any]) -> list[str]:
    """The day before each death, the last day it could have happened, and the export's dates."""
    people = {p["id"]: p for p in doc["facts"]["people"]}
    out = set(doc["expected"])
    for death in doc["deaths"]:
        person = people[death["person"]]
        first = date.fromisoformat(person["died_from"])
        out |= {(first - timedelta(days=1)).isoformat(), person["died_to"]}
    return sorted(out)


@pytest.mark.parametrize("export", EXPORTS, ids=lambda p: p.stem)
def test_an_imported_family_owns_what_the_engine_says(
    wc: Any, export: Path, tmp_path: Path
) -> None:
    doc = json.loads(export.read_text())
    imported = tmp_path / "family.rl"
    run = subprocess.run(
        wc.import_argv(CSV / export.stem, imported), capture_output=True, text=True, env=ENV
    )
    assert run.returncode == 0, run.stdout + run.stderr
    built = tmp_path / "engine"
    engine_store.build_folder(
        load_family(REPO_ROOT / "families" / f"{export.stem}.json"), load_rules(), built
    )
    days = dates(doc)
    engine = engine_store.holdings(built, {"expected": dict.fromkeys(days), "facts": doc["facts"]})
    for day, rows in doc["expected"].items():
        assert engine[day] == rows, (export.stem, day)
    checked = 0
    for day in days:
        for tract in sorted(t["id"] for t in doc["facts"]["tracts"]):
            want = [
                {k: v for k, v in r.items() if k != "tract"}
                for r in engine[day]
                if r["tract"] == tract
            ]
            got = [
                {k: v for k, v in r.items() if k != "name"} for r in holdings(imported, tract, day)
            ]
            assert want and got == want, (export.stem, day, tract)
            checked += 1
    assert checked >= 2


def test_a_family_with_a_settled_death_has_its_shares_as_edges(wc: Any) -> None:
    text = (CSV / "reed-v-norman" / "passed_to.csv").read_text()
    assert text.splitlines()[0].startswith(":START_ID,:END_ID,num:int,den:int")
    assert "jj-reed,jc-reed,1,2," in text


def test_the_readme_block_runs_as_printed(tmp_path: Path) -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("\n### Seed a store from CSV\n", 1)[1].split("\n### ", 1)[0]
    (commands,) = re.findall(r"(?ms)^```bash\n(.*?)^```$", section)
    (shown,) = re.findall(r"(?ms)^```text\n(.*?)^```$", section)
    status = ["git", "status", "--porcelain", "--ignored"]
    before = subprocess.run(status, cwd=REPO_ROOT, capture_output=True, text=True).stdout
    run = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", commands],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=300,
        env={**ENV, "TMPDIR": str(tmp_path)},
    )  # fmt: skip
    assert run.returncode == 0, run.stderr
    assert run.stdout == shown
    assert list(tmp_path.glob("every-heir.*/reed.rl"))
    assert subprocess.run(status, cwd=REPO_ROOT, capture_output=True, text=True).stdout == before


def rows(store: Path, query: str) -> list[dict[str, Any]]:
    run = subprocess.run(
        ["relate", "--database", str(store), "--read-only", "--mode", "jsonl", "--max-rows", "0",
         query],
        capture_output=True, text=True, env=ENV, timeout=120,
    )  # fmt: skip
    assert run.returncode == 0, run.stderr
    return [json.loads(line) for line in run.stdout.splitlines()]


def test_the_store_family_imports_to_the_same_people_tracts_and_edges(
    wc: Any, tmp_path: Path
) -> None:
    """reed-v-norman is the family in data/every-heir.rl, so the CSV copy must match it."""
    store = tmp_path / "reed.rl"
    run = subprocess.run(
        wc.import_argv(CSV / "reed-v-norman", store), capture_output=True, text=True, env=ENV
    )
    assert run.returncode == 0, run.stdout + run.stderr
    nodes = "MATCH (n:{label}) RETURN properties(n) AS p ORDER BY n.id"
    edges = (
        "MATCH (a)-[r:{kind}]->(b) RETURN a.id AS a, b.id AS b, properties(r) AS p ORDER BY a, b"
    )
    committed = REPO_ROOT / "data" / "every-heir.rl"
    compared = 0
    for query in [nodes.format(label=label) for label in ("Person", "Tract")] + [
        edges.format(kind=kind) for kind in ("HELD", "PASSED_TO", "CHILD_OF", "MARRIED")
    ]:
        want = rows(committed, query)
        assert want, query
        assert rows(store, query) == want, query
        compared += len(want)
    assert compared >= 30
