"""data/csv/ holds each court family's settled graph as CSV node and relationship files, written
from data/export by scripts/write_csv.py. `relate import` builds a store from them, and that
store's holdings, read with the engine's own cypher/holdings.cypher, equal the engine's for every
court family on every date that matters: the day before each death, the last day each death could
have happened, and each date the export records. Every property of every node and edge the CSV
carries also equals the engine's, value and stored type. The committed store, rules and engine
stay untouched."""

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


def readme_commands() -> str:
    readme = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    section = readme.split("\n### Seed a store from CSV\n", 1)[1].split("\n### ", 1)[0]
    (commands,) = re.findall(r"(?ms)^```bash\n(.*?)^```$", section)
    return str(commands)


def shimmed(tmp_path: Path, fail_on: str) -> tuple[dict[str, str], Path]:
    """A PATH whose relate logs each call and exits 6 when its first argument is `fail_on`."""
    shim = tmp_path / "shim"
    shim.mkdir()
    log = tmp_path / "relate-calls.log"
    (shim / "relate").write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$*" >> "{log}"\n'
        f'if [ "$1" = "{fail_on}" ]; then exit 6; fi\n'
        "exit 0\n",
        encoding="utf-8",
    )
    (shim / "relate").chmod(0o755)
    return {**ENV, "PATH": f"{shim}:{ENV['PATH']}"}, log


def test_the_readme_block_stops_when_the_temp_folder_fails(tmp_path: Path) -> None:
    """Plain bash, no -e: a failed mktemp must not send the import to /reed.rl."""
    env, log = shimmed(tmp_path, fail_on="none")
    env["TMPDIR"] = str(tmp_path / "missing" / "folder")
    run = subprocess.run(
        ["bash", "-c", readme_commands()],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=60, env=env,
    )  # fmt: skip
    assert run.returncode != 0
    assert not log.exists(), log.read_text()
    assert not Path("/reed.rl").exists()


def test_the_readme_block_stops_when_the_import_fails(tmp_path: Path) -> None:
    env, log = shimmed(tmp_path, fail_on="import")
    env["TMPDIR"] = str(tmp_path)
    run = subprocess.run(
        ["bash", "-c", readme_commands()],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=60, env=env,
    )  # fmt: skip
    assert run.returncode == 6
    calls = log.read_text().splitlines()
    assert len(calls) == 1 and calls[0].startswith("import --database "), calls


def test_the_readme_block_runs_as_printed(tmp_path: Path) -> None:
    readme = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    section = readme.split("\n### Seed a store from CSV\n", 1)[1].split("\n### ", 1)[0]
    (commands,) = re.findall(r"(?ms)^```bash\n(.*?)^```$", section)
    (shown,) = re.findall(r"(?ms)^```text\n(.*?)^```$", section)
    status = ["git", "status", "--porcelain", "--ignored"]
    before = subprocess.run(status, cwd=REPO_ROOT, capture_output=True, text=True).stdout
    run = subprocess.run(
        ["bash", "-c", commands],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=300,
        env={**ENV, "TMPDIR": str(tmp_path)},
    )  # fmt: skip
    assert run.returncode == 0, run.stderr
    assert run.stdout == shown
    # The block ends by deleting the folder it made, once the store has answered.
    assert run.stdout and not list(tmp_path.glob("every-heir.*"))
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


TYPED = "properties({v}) AS p, [k IN keys({v}) | k + ':' + valueType({v}[k])] AS t"
CARRIED = {
    **{label: f"MATCH (n:{label}) RETURN " + TYPED.format(v="n") for label in ("Person", "Tract")},
    **{
        kind: f"MATCH (a)-[r:{kind}]->(b) RETURN a.id AS a, b.id AS b, " + TYPED.format(v="r")
        for kind in ("HELD", "PASSED_TO", "CHILD_OF", "MARRIED", "DIED_WITH")
    },
}


def stored(store: Path) -> dict[str, list[str]]:
    """Every node and edge the CSV files carry, with each property's value and its stored type."""
    out = {}
    for name, query in CARRIED.items():
        found = [{**row, "t": sorted(row["t"])} for row in rows(store, query)]
        out[name] = sorted(json.dumps(row, sort_keys=True) for row in found)
    return out


def imported_from(wc: Any, folder: Path, store: Path) -> Path:
    run = subprocess.run(wc.import_argv(folder, store), capture_output=True, text=True, env=ENV)
    assert run.returncode == 0, run.stdout + run.stderr
    return store


def engine_built(family: str, folder: Path) -> Path:
    engine_store.build_folder(
        load_family(REPO_ROOT / "families" / f"{family}.json"), load_rules(), folder
    )
    return folder


@pytest.mark.parametrize("export", EXPORTS, ids=lambda p: p.stem)
def test_an_imported_family_stores_what_the_engine_stores(
    wc: Any, export: Path, tmp_path: Path
) -> None:
    """Values and stored types, for every property of every node and edge the CSV carries: dates
    as DATE, share fractions as INTEGER, every PASSED_TO edge's death window and rule."""
    want = stored(engine_built(export.stem, tmp_path / "engine"))
    assert want["Person"] and want["Tract"] and want["HELD"], export.stem
    assert any('"died_from:DATE NOT NULL"' in row for row in want["Person"]), export.stem
    got = stored(imported_from(wc, CSV / export.stem, tmp_path / "family.rl"))
    for name in CARRIED:
        assert got[name] == want[name], (export.stem, name)


def rewrite(path: Path, change: Any) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(change(lines)) + "\n", encoding="utf-8")


def test_a_lost_date_or_a_moved_death_fails_the_comparison(wc: Any, tmp_path: Path) -> None:
    """The planted control: the two changes that left sampled holdings the same must fail here."""
    family = "jones-v-alexander"
    want = stored(engine_built(family, tmp_path / "engine"))

    def drop_died_from(lines: list[str]) -> list[str]:
        at = lines[0].split(",").index("died_from:date")
        return [",".join(c for i, c in enumerate(line.split(",")) if i != at) for line in lines]

    def move_died_to(lines: list[str]) -> list[str]:
        return [lines[0], *(line.replace(",1924-12-31,", ",1924-01-01,") for line in lines[1:])]

    for n, change in enumerate((drop_died_from, move_died_to)):
        copy = tmp_path / f"csv-{n}"
        shutil.copytree(CSV / family, copy)
        before = (copy / "passed_to.csv").read_text(encoding="utf-8")
        rewrite(copy / "passed_to.csv", change)
        assert (copy / "passed_to.csv").read_text(encoding="utf-8") != before, change.__name__
        got = stored(imported_from(wc, copy, tmp_path / f"changed-{n}.rl"))
        assert got["PASSED_TO"] != want["PASSED_TO"], change.__name__
        assert got["Person"] == want["Person"], change.__name__
