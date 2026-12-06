"""How each owner on a date is linked to the first holder: cypher/questions/owner_route.cypher
takes holdings' owners and, for each, the shortest route over recorded CHILD_OF and MARRIED links
(ALL SHORTEST, the first route by node ids, with the number of equally short ones). It names the
links as the graph records them (child of, parent of, married to) and never a legal label the
engine doesn't model, such as step, half blood or adopted."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import relate

from everyheir import cli, store
from everyheir.cypher import query
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT

TODAY = "2026-12-05"
QUERY = "questions/owner_route"
JJ, RACHEL, ELIZABETH = "J. J. Reed", "Rachel Norman Reed", "Elizabeth Norman Reed"
DJ = "a son of Rachel Norman Reed by her first marriage"
GRANDCHILDREN = [
    ("grandchild-1", "Pranthia Robinson"),
    ("grandchild-2", "Fannie Middleton"),
    ("grandchild-3", "Ruth Davis"),
    ("grandchild-4", "Roland Reed"),
    ("grandchild-5", "Norman Reed"),
]


def routes(path: Path = store.STORE, as_of: str = TODAY, writable: bool = False) -> list[Any]:
    graph = Graph.open(path, writable=writable)
    try:
        return graph.query(query(QUERY), tract="reed-premises", as_of=as_of)
    finally:
        graph.close()


def plain(rows: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    return [(r["owner"], r["first_holder"], r["ties"], r["steps"]) for r in rows]


def route_ids(row: dict[str, Any]) -> list[str]:
    """The person ids along the returned path, in order."""
    value = row["route"]
    nodes = value.nodes if hasattr(value, "nodes") else [v for v in value if v["kind"] == "node"]
    ids = [n.properties["id"] if hasattr(n, "properties") else n["properties"]["id"] for n in nodes]
    return [str(i) for i in ids]


def test_each_reed_owner_today_and_the_route_to_jj_reed() -> None:
    """J. C. Reed is J. J. Reed's child. Everyone else holds through Rachel's estate, and the
    graph links them to J. J. Reed only through his marriage to her."""
    via = f"{JJ}, married to {RACHEL}, parent of"
    assert plain(routes()) == [
        ("dj-norman", "jj-reed", 1, f"{via} {DJ}"),
        *(
            (who, "jj-reed", 1, f"{via} {ELIZABETH}, parent of {name}")
            for who, name in GRANDCHILDREN
        ),
        ("jb-norman", "jj-reed", 1, f"{via} J. B. Norman"),
        ("jc-reed", "jj-reed", 1, f"{JJ}, parent of J. C. Reed"),
    ]


def test_the_path_it_returns_is_the_route_it_names() -> None:
    rows = {r["owner"]: r for r in routes()}
    assert route_ids(rows["jc-reed"]) == ["jj-reed", "jc-reed"]
    assert route_ids(rows["grandchild-1"]) == [
        "jj-reed",
        "rachel-norman-reed",
        "elizabeth-norman-reed",
        "grandchild-1",
    ]


@pytest.mark.parametrize("as_of", ["1899-12-31", "1920-12-31", "1923-01-27", TODAY])
def test_the_owners_are_holdings_owners_on_that_date(as_of: str) -> None:
    graph = Graph.open(store.STORE)
    try:
        held = graph.query(query("holdings"), tract="reed-premises", as_of=as_of)
    finally:
        graph.close()
    assert [r["owner"] for r in routes(as_of=as_of)] == [r["owner"] for r in held]


def test_before_the_first_death_the_holder_is_the_owner_and_the_route_is_one_name() -> None:
    assert plain(routes(as_of="1897-12-31")) == [("jj-reed", "jj-reed", 1, JJ)]


def test_it_names_only_the_links_the_graph_records() -> None:
    text = (REPO_ROOT / "cypher" / f"{QUERY}.cypher").read_text(encoding="utf-8")
    code = "\n".join(line.split("//", 1)[0] for line in text.splitlines())
    assert re.findall(r"(?:THEN|ELSE) '([a-z ]+)'", code) == ["married to", "child of", "parent of"]
    # Every word the query can put in a reply comes from a quoted string in it.
    quoted = " ".join(re.findall(r"'([^']*)'", code)).lower()
    for word in ("step", "half", "adopt", "blood", "sibling", "cousin", "nephew", "niece"):
        assert word not in quoted, word
    words = {"married", "to", "child", "parent", "of"}
    for row in routes():
        names = [JJ, RACHEL, ELIZABETH, DJ, "J. B. Norman", "J. C. Reed"]
        names += [name for _, name in GRANDCHILDREN]
        rest = row["steps"]
        for name in sorted(names, key=len, reverse=True):
            rest = rest.replace(name, "")
        assert set(re.findall(r"[a-z]+", rest)) <= words, row["steps"]


def copy_store(tmp_path: Path) -> Path:
    path = tmp_path / "every-heir.rl"
    shutil.copyfile(store.STORE, path)
    return path


def change(path: Path, statement: str) -> None:
    db = relate.Database(str(path))
    try:
        db.execute(statement)
    finally:
        db.close()


def test_equally_short_routes_are_counted_and_the_first_by_ids_is_shown(tmp_path: Path) -> None:
    """A second route as short as the first, through a made-up person whose id sorts before
    rachel-norman-reed: both are counted, and the one through the smaller id is shown."""
    path = copy_store(tmp_path)
    change(
        path,
        "MATCH (jj:Person {id: 'jj-reed'}), (dj:Person {id: 'dj-norman'})"
        " CREATE (other:Person {id: 'a-tie', name: 'Tie'}),"
        " (jj)-[:MARRIED]->(other), (dj)-[:CHILD_OF]->(other)",
    )
    rows = {r["owner"]: r for r in routes(path)}
    assert (rows["dj-norman"]["ties"], rows["dj-norman"]["steps"]) == (
        2,
        f"{JJ}, married to Tie, parent of {DJ}",
    )
    assert rows["jb-norman"]["ties"] == 1


def test_an_owner_with_no_recorded_link_gets_no_route(tmp_path: Path) -> None:
    """On a copy with J. B. Norman's own child link taken out, nothing links him to J. J. Reed,
    though he still holds through Rachel's estate."""
    path = copy_store(tmp_path)
    change(path, "MATCH (:Person {id: 'jb-norman'})-[r:CHILD_OF|MARRIED]-() DELETE r")
    rows = {r["owner"]: r for r in routes(path)}
    assert (rows["jb-norman"]["ties"], rows["jb-norman"]["steps"], rows["jb-norman"]["route"]) == (
        0,
        None,
        None,
    )
    assert rows["jc-reed"]["steps"] == f"{JJ}, parent of J. C. Reed"


def relate_rows(as_of: str) -> list[dict[str, Any]]:
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"} | {"DO_NOT_TRACK": "1"}
    run = subprocess.run(
        [
            store.relate_cli(),
            "--database",
            "data/every-heir.rl",
            "--read-only",
            "--mode",
            "jsonl",
            "--max-rows",
            "0",
            "--param",
            "tract=reed-premises",
            "--param",
            f'as_of="{as_of}"',
            query(QUERY),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    return [json.loads(line) for line in run.stdout.splitlines() if line.strip()]


def test_the_relate_cli_gives_the_same_routes_and_leaves_the_store_alone() -> None:
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    rows = relate_rows(TODAY)
    assert plain(rows) == plain(routes())
    assert [route_ids(r) for r in rows] == [route_ids(r) for r in routes()]
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before


def test_the_cli_prints_each_owner_and_their_route(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["route", "--asof", TODAY]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "Every Heir routes. Georgia only. Not legal advice."
    assert "the committed store data/every-heir.rl: Reed v. Norman, 157 Ga. 183 (1924)" in lines
    assert f"owners of reed-premises on {TODAY}, each linked to the first holder jj-reed:" in lines
    assert f"  jc-reed  {JJ}, parent of J. C. Reed" in lines
    assert f"  jb-norman  {JJ}, married to {RACHEL}, parent of J. B. Norman" in lines
    assert any(line.startswith("  shows the recorded child and marriage links") for line in lines)
    assert lines[-1] == "Georgia only. Not legal advice."


def test_the_cli_refuses_an_unknown_tract(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["route", "--tract", "nowhere", "--asof", TODAY]) == cli.EXIT_USAGE
    assert "no tract nowhere in the committed store" in capsys.readouterr().err


def test_the_cli_names_no_owners_on_a_date_inside_a_death_range(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Rachel died some time in 1920, so her heirs can't be named on 1920-06-01, as holdings
    refuses that date."""
    assert cli.main(["route", "--asof", "1920-06-01"]) == cli.EXIT_DATE_UNCLEAR
    lines = capsys.readouterr().out.splitlines()
    assert (
        "no owners on 1920-06-01: as_of_unclear: Rachel Norman Reed died in a date range that"
        " includes 1920-06-01, so it is not known whether the share had passed on that date"
    ) in lines
    assert not any(line.startswith("owners of") for line in lines)


def try_it_section() -> str:
    text = (REPO_ROOT / "docs" / "try-it.md").read_text(encoding="utf-8")
    heading = "\n### How each owner is linked to the first holder\n"
    return text.split(heading, 1)[1].split("\n### ", 1)[0]


def test_the_try_it_section_runs_as_printed(capsys: pytest.CaptureFixture[str]) -> None:
    section = try_it_section()
    commands = re.findall(r"(?ms)^```bash\n(.*?)^```$", section)
    (shown,) = re.findall(r"(?ms)^```text\n(.*?)^```$", section)
    assert len(commands) == 2
    everyheir, relate_line = (c.strip() for c in commands)
    words = shlex.split(everyheir)
    assert words[:3] == ["uv", "run", "everyheir"]
    assert cli.main(words[3:]) == 0
    assert capsys.readouterr().out == shown
    # The relate line with only what a plain shell has, as tests/test_relate_cli_block.py runs
    # its block, so a local run sees what CI and a judge see.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
    run = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", relate_line],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    assert run.returncode == 0, run.stderr
    rows = [json.loads(line) for line in run.stdout.splitlines() if line.strip()]
    assert plain(rows) == plain(routes(as_of="2026-12-05"))
