"""The same JSON parameters give the same rows through Python, the CLI and MCP.

The CLI's `--param` and MCP's `read_cypher` carry a date as a JSON string. Every shared Cypher
file wraps its date parameters in `date()`, which takes a string or a date, so a string can
never compare against a stored date and quietly match nothing.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from everyheir.cypher import query
from everyheir.engine import Graph, Settlement

DIED = (date(2010, 5, 1), date(2010, 5, 31))
# 2**53 + 1: the first whole number a JavaScript number cannot hold exactly.
BEYOND_DOUBLES = 9007199254740993
ALIVE = date(2016, 1, 1)
QUIET = {**os.environ, "DO_NOT_TRACK": "1", "RELATE_TELEMETRY": "off"}


def relate_cli() -> str:
    path = shutil.which("relate")
    assert path is not None, "install the relate CLI 1.5.0: these tests run it"
    version = subprocess.run([path, "--version"], capture_output=True, text=True, check=True)
    assert version.stdout.startswith("Relate v1.5.0"), version.stdout
    return path


@pytest.fixture(scope="module")
def store(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("parity") / "store"
    g = Graph.new(path=path, development=True)
    g.add_person("x", "decedent", died=DIED, sex="M")
    g.add_holding("x", "home", "home place", 1, 1)
    for child in ("c1", "c2"):
        g.add_person(child, child, alive_on=ALIVE)
        g.add_child(child, "x")
    g.add_person("h", "holder of a sliver", alive_on=ALIVE)
    g.add_holding("h", "sliver", "a sliver of land", 1, BEYOND_DOUBLES)
    assert isinstance(g.settle("x"), Settlement)
    g.flush()
    g.close()
    return path


def through_python(store: Path, name: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    g = Graph.open(store)
    try:
        return g.query(query(name), **params)
    finally:
        g.close()


def through_cli(store: Path, name: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    args = [relate_cli(), "query", "-d", str(store), "--jsonl"]
    for key, value in params.items():
        args += ["--param", f"{key}={json.dumps(value)}"]
    run = subprocess.run(
        args, input=query(name), capture_output=True, text=True, env=QUIET, timeout=60
    )
    assert run.returncode == 0, run.stderr
    return [json.loads(line) for line in run.stdout.splitlines() if line.strip()]


def mcp_read(store: Path, name: str, params: dict[str, Any]) -> dict[str, Any]:
    server = subprocess.Popen(
        [relate_cli(), "serve", "-d", str(store), "--read-only", "--mcp", "stdio"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        env=QUIET,
    )
    assert server.stdin is not None and server.stdout is not None

    def call(message: dict[str, Any]) -> dict[str, Any] | None:
        assert server.stdin is not None and server.stdout is not None
        server.stdin.write(json.dumps(message) + "\n")
        server.stdin.flush()
        if "id" not in message:
            return None
        reply: dict[str, Any] = json.loads(server.stdout.readline())
        return reply

    try:
        hello = {"protocolVersion": "2025-06-18", "capabilities": {}}
        hello["clientInfo"] = {"name": "every-heir-tests", "version": "0"}
        call({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": hello})
        call({"jsonrpc": "2.0", "method": "notifications/initialized"})
        arguments = {"statement": query(name), "parameters": params}
        reply = call(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "read_cypher", "arguments": arguments},
            }
        )
    finally:
        server.stdin.close()
        server.wait(timeout=30)
    assert reply is not None and "result" in reply, reply
    assert not reply["result"].get("isError"), reply
    body: dict[str, Any] = json.loads(reply["result"]["content"][0]["text"])
    assert body["error"] is None, body["error"]
    return body


def through_mcp(store: Path, name: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = mcp_read(store, name, params)["rows"]
    return rows


HALF = {"num": "1", "den": "2", "paths": 1, "died_unsettled": False}
CASES = [
    (
        "holdings",
        {"tract": "home", "as_of": "2012-01-01"},
        [{"owner": "c1", "name": "c1", **HALF}, {"owner": "c2", "name": "c2", **HALF}],
    ),
    (
        "holdings",
        {"tract": "home", "as_of": "2010-04-01"},
        [
            {
                "owner": "x",
                "name": "decedent",
                "num": "1",
                "den": "1",
                "paths": 1,
                "died_unsettled": False,
            }
        ],
    ),
    (
        "holdings_unclear",
        {"tract": "home", "as_of": "2010-05-15"},
        [{"id": "x", "name": "decedent"}],
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_python_with_dates_gives_the_expected_rows(
    store: Path, name: str, params: dict[str, Any], expected: list[dict[str, Any]]
) -> None:
    as_dates = {k: date.fromisoformat(v) if k == "as_of" else v for k, v in params.items()}
    assert through_python(store, name, as_dates) == expected


@pytest.mark.parametrize("leg", [through_python, through_cli, through_mcp])
@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_json_parameters_give_the_same_rows_on_every_surface(
    store: Path, leg: Any, name: str, params: dict[str, Any], expected: list[dict[str, Any]]
) -> None:
    assert leg(store, name, params) == expected


PERSON = {
    "id": "p",
    "name": "p",
    "born_from": "1950-01-01",
    "born_to": "1950-12-31",
    "died_from": "2010-05-01",
    "died_to": "2010-05-31",
    "alive_on": "2009-06-01",
    "sex": "F",
    "spouse_election": None,
}
DATE_FIELDS = ("born_from", "born_to", "died_from", "died_to", "alive_on")
STORED = "MATCH (p:Person {id: 'p'}) RETURN " + ", ".join(
    f"p.{f} AS {f}, valueType(p.{f}) AS {f}_type" for f in DATE_FIELDS
)


def test_a_person_written_with_json_dates_through_the_cli_stores_dates(tmp_path: Path) -> None:
    path = tmp_path / "store"
    Graph.new(path=path).close()
    args = [relate_cli(), "query", "-d", str(path), "--jsonl"]
    for key, value in PERSON.items():
        args += ["--param", f"{key}={json.dumps(value)}"]
    run = subprocess.run(
        args, input=query("add_person"), capture_output=True, text=True, env=QUIET, timeout=60
    )
    assert run.returncode == 0, run.stderr
    g = Graph.open(path)
    try:
        (row,) = g.query(STORED)
    finally:
        g.close()
    for field in DATE_FIELDS:
        assert row[f"{field}_type"] == "DATE NOT NULL", (field, row[field])
        assert row[field] == date.fromisoformat(str(PERSON[field]))


# Every parameter the shared Cypher files take, sorted into dates and everything else. A new
# parameter fails this test until it is placed, and every date parameter must be read through
# date() wherever it appears outside a comment.
DATE_PARAMETERS = frozenset(
    {"alive_on", "as_of", "born_from", "born_to", "died_from", "died_to", "end_before", "start"}
)
OTHER_PARAMETERS = frozenset(
    {
        "a", "applies_to", "b", "child", "cite", "cited", "den", "descendants", "election", "era",
        "floor_den",
        "floor_num", "gap_code", "gap_reason", "id", "ids", "name", "nodes", "num", "ontology",
        "owner", "pairs", "parent", "person", "person_checked", "person_problems", "problems", "q",
        "quote", "quotes", "relationships", "requires_election", "rule", "sex", "shares",
        "spouse_election", "spouse_mode", "title", "tract", "tract_name", "unsettled_line_counts",
        "verified", "x",
    }
)  # fmt: skip


def code_lines() -> list[tuple[str, str]]:
    lines = []
    for path in sorted((Path(__file__).parents[1] / "cypher").glob("*.cypher")):
        for line in path.read_text(encoding="utf-8").splitlines():
            code = line.split("//", 1)[0]
            if code.strip():
                lines.append((path.name, code))
    return lines


def test_every_cypher_parameter_is_sorted_into_dates_or_not() -> None:
    import re

    used = {m for _, code in code_lines() for m in re.findall(r"\$([a-z_]+)", code)}
    assert used, "no parameters found; the scan read nothing"
    assert used - DATE_PARAMETERS - OTHER_PARAMETERS == set()
    assert used >= DATE_PARAMETERS


def test_every_date_parameter_is_read_through_date() -> None:
    import re

    bare = [
        (name, code.strip())
        for name, code in code_lines()
        for m in re.finditer(r"(date\()?\$([a-z_]+)\b", code)
        if m.group(2) in DATE_PARAMETERS and not m.group(1)
    ]
    assert bare == []


def test_a_date_that_does_not_parse_is_an_error_not_an_answer(store: Path) -> None:
    args = [relate_cli(), "query", "-d", str(store), "--jsonl"]
    args += ["--param", 'tract="home"', "--param", 'as_of="the spring of 2012"']
    run = subprocess.run(
        args, input=query("holdings"), capture_output=True, text=True, env=QUIET, timeout=60
    )
    assert run.returncode != 0, run.stdout
    assert "cannot parse date" in run.stderr + run.stdout


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_an_mcp_read_carries_no_unbounded_path_notice(
    store: Path, name: str, params: dict[str, Any], expected: list[dict[str, Any]]
) -> None:
    body = mcp_read(store, name, params)
    assert body["rows"] == expected
    codes = [n["code"] for n in body.get("notifications") or []]
    assert not [c for c in codes if "Unbounded" in c], codes


SLIVER = {"tract": "sliver", "as_of": "2012-01-01"}


@pytest.mark.parametrize("leg", [through_python, through_cli, through_mcp])
def test_a_share_beyond_double_precision_crosses_every_surface_exactly(
    store: Path, leg: Any
) -> None:
    (row,) = leg(store, "holdings", SLIVER)
    assert (row["num"], row["den"]) == ("1", str(BEYOND_DOUBLES))


def test_the_engine_reads_a_wire_string_back_as_the_exact_fraction(store: Path) -> None:
    g = Graph.open(store)
    try:
        held = g.holdings("sliver", date(2012, 1, 1))
    finally:
        g.close()
    assert [(h.owner, h.num, h.den) for h in held.owners] == [("h", 1, BEYOND_DOUBLES)]


def test_every_numerator_and_denominator_leaves_cypher_as_a_string() -> None:
    import re

    returned = [
        (name, m.group(0))
        for name, code in code_lines()
        for m in re.finditer(r"(\S+)\s+AS\s+(num|den)\b", code)
        if not m.group(1).startswith("toString(")
    ]
    assert returned == []
    held_total = (Path(__file__).parents[1] / "cypher" / "held_total.cypher").read_text()
    assert "[toString(h.num), toString(h.den)]" in held_total


def test_the_store_names_its_engine_version_in_one_row(store: Path) -> None:
    import relate

    g = Graph.open(store)
    try:
        rows = g.query(query("engine_version"))
    finally:
        g.close()
    assert rows == [{"version": relate.__version__}]
    assert relate.__version__ == "1.5.0"


@pytest.mark.parametrize("leg", [through_python, through_cli, through_mcp])
def test_every_surface_reads_the_same_engine_version(store: Path, leg: Any) -> None:
    assert leg(store, "engine_version", {}) == [{"version": "1.5.0"}]
