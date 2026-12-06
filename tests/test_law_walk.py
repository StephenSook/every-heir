"""Law search that walks into the family's shares, on the committed store data/every-heir.rl:
one read-only statement (cypher/questions/law_walk.cypher) goes from the full-text index on the
statute lines to the deaths settled under each rule era, the shares that cite the matching line,
and the owners on a date whose land passed through those shares. The same file answers through
the everyheir CLI, the relate CLI and Relate's own MCP server, and its arithmetic is
cypher/holdings.cypher's."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import relate

from everyheir import cli, search, store
from everyheir.cypher import query
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT
from test_store_pin import pin

if TYPE_CHECKING:
    from mcp_client import Session as Session
    from mcp_client import readme_server as readme_server
else:
    spec = importlib.util.spec_from_file_location("mcp_client", REPO_ROOT / "scripts/mcp_client.py")
    assert spec is not None and spec.loader is not None
    client = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = client
    spec.loader.exec_module(client)
    Session = client.Session
    readme_server = client.readme_server

TODAY = "2026-12-05"
ERA = "ga-1863-widow-elects"


def walk(text: str, as_of: str = TODAY) -> list[dict[str, Any]]:
    graph = Graph.open(store.STORE)
    try:
        return search.walk(graph, text, as_of)
    finally:
        graph.close()


def holdings(as_of: str = TODAY) -> dict[str, Fraction]:
    graph = Graph.open(store.STORE)
    try:
        rows = graph.query(query("holdings"), tract="reed-premises", as_of=as_of)
    finally:
        graph.close()
    return {r["owner"]: Fraction(int(r["num"]), int(r["den"])) for r in rows}


def owner(who: str, name: str, num: int, den: int) -> dict[str, Any]:
    return {
        "tract": "reed-premises",
        "owner": who,
        "name": name,
        "num": str(num),
        "den": str(den),
        "died_unsettled": False,
    }


GRANDCHILDREN = [
    ("grandchild-1", "Pranthia Robinson"),
    ("grandchild-2", "Fannie Middleton"),
    ("grandchild-3", "Ruth Davis"),
    ("grandchild-4", "Roland Reed"),
    ("grandchild-5", "Norman Reed"),
]


def test_wife_walks_from_the_statute_line_to_the_owners_whose_land_rests_on_it() -> None:
    """Reed v. Norman: "wife" finds Code of 1863 § 2452(3), the line J. J. Reed's widow took
    her half under. That half went on to Rachel's heirs at her own death, so the owners today
    whose land passed through it hold 1/8, 1/8, 1/8 and five times 1/40: 1/2 in all."""
    rows = walk("wife")
    walked = [r for r in rows if r["shares"]]
    assert [(r["quote"], r["era"], r["cite"]) for r in walked] == [
        ("spouse-and-descendants", ERA, "Code of 1863 § 2452(3)")
    ]
    (row,) = walked
    assert row["shares"] == [
        {
            "decedent": "jj-reed",
            "decedent_name": "J. J. Reed",
            "heir": "rachel-norman-reed",
            "heir_name": "Rachel Norman Reed",
            "num": "1",
            "den": "2",
        }
    ]
    assert row["owners"] == [
        owner("dj-norman", "a son of Rachel Norman Reed by her first marriage", 1, 8),
        *(owner(who, name, 1, 40) for who, name in GRANDCHILDREN),
        owner("jb-norman", "J. B. Norman", 1, 8),
        owner("jc-reed", "J. C. Reed", 1, 8),
    ]
    total = sum(Fraction(int(o["num"]), int(o["den"])) for o in row["owners"])
    assert total == Fraction(1, 2)
    assert all(r["owners"] == [] for r in rows if not r["shares"])


def test_children_reaches_every_owner_with_the_whole_holding() -> None:
    """Every path in Reed passes through a share that cites the children line (J. C. Reed's
    half at his father's death, and all of Rachel's estate), so its owners are holdings'
    owners with holdings' own fractions: J. C. Reed's 5/8 comes back whole."""
    rows = {(r["quote"], r["era"]): r for r in walk("children")}
    row = rows[("children-first-degree", ERA)]
    assert [(s["decedent"], s["heir"], s["num"], s["den"]) for s in row["shares"]] == [
        ("jj-reed", "jc-reed", "1", "2"),
        ("rachel-norman-reed", "dj-norman", "1", "4"),
        *(("rachel-norman-reed", who, "1", "20") for who, _ in GRANDCHILDREN),
        ("rachel-norman-reed", "jb-norman", "1", "4"),
        ("rachel-norman-reed", "jc-reed", "1", "4"),
    ]
    got = {o["owner"]: Fraction(int(o["num"]), int(o["den"])) for o in row["owners"]}
    assert got == holdings()
    assert got["jc-reed"] == Fraction(5, 8)


TEXTS = (*search.TEXTS, "wife", "children", "posthumous", "child's part", "dower")


@pytest.mark.parametrize("text", TEXTS)
def test_the_lines_found_are_search_quotes_lines_in_its_order(text: str) -> None:
    """The walk adds to each line law search finds; it never drops, adds or reorders one."""
    graph = Graph.open(store.STORE)
    try:
        found = [(r["quote"], r["era"]) for r in search.search(graph, text)]
        walked = search.walk(graph, text, TODAY)
    finally:
        graph.close()
    assert [(r["quote"], r["era"]) for r in walked] == found
    for row in walked:
        assert set(row) == {"quote", "era", "cite", "source", "shares", "owners", "unclear"}
        assert row["unclear"] == []
        assert all(s["num"] and s["den"] for s in row["shares"])


@pytest.mark.parametrize("text", TEXTS)
def test_no_owner_rests_on_a_line_for_more_than_they_hold(text: str) -> None:
    held = holdings()
    for row in walk(text):
        for o in row["owners"]:
            assert o["owner"] in held, (text, row["quote"], o)
            part = Fraction(int(o["num"]), int(o["den"]))
            assert 0 < part <= held[o["owner"]], (text, row["quote"], o)


def test_a_date_reads_only_deaths_certainly_over_by_then() -> None:
    """J. J. Reed died between 1898 and 1899, Rachel by 1920. On 1899-12-31 only his death
    counts: J. C. Reed holds his father's half through the children line, and Rachel still
    holds hers. Before 1898 no share counts at all."""
    rows = {(r["quote"], r["era"]): r for r in walk("children", "1899-12-31")}
    row = rows[("children-first-degree", ERA)]
    assert [(s["decedent"], s["heir"]) for s in row["shares"]] == [("jj-reed", "jc-reed")]
    assert row["owners"] == [owner("jc-reed", "J. C. Reed", 1, 2)]
    assert all(r["shares"] == r["owners"] == [] for r in walk("children wife", "1897-12-31"))


def test_a_path_counts_only_when_every_death_on_it_is_over() -> None:
    """On 1899-12-31 Rachel holds her half from J. J. Reed and hasn't died: her later heirs
    hold nothing through the widow's line yet."""
    rows = {(r["quote"], r["era"]): r for r in walk("wife", "1899-12-31")}
    row = rows[("spouse-and-descendants", ERA)]
    assert row["owners"] == [owner("rachel-norman-reed", "Rachel Norman Reed", 1, 2)]


def test_a_date_inside_a_death_range_has_no_owners() -> None:
    """Rachel died some time in 1920. On 1920-06-01 it isn't known whether her share had
    passed, so the walk names her as unclear and names no owners, as holdings refuses the
    date. The shares at J. J. Reed's death, over by then, still show."""
    rows = walk("wife children", "1920-06-01")
    assert rows and all(
        r["unclear"] == [{"id": "rachel-norman-reed", "name": "Rachel Norman Reed"}] for r in rows
    )
    assert all(r["owners"] == [] for r in rows)
    walked = {(r["quote"], r["era"]): r for r in rows if r["shares"]}
    assert set(walked) == {("spouse-and-descendants", ERA), ("children-first-degree", ERA)}


def test_a_path_through_two_cited_shares_counts_once(tmp_path: Path) -> None:
    """On a copy where Rachel's shares cite the widow's line too, the path from J. J. Reed
    through Rachel to each heir passes two shares citing it. Each path still counts once: the
    owners hold 1/2 between them, never more than holdings gives them."""
    path = tmp_path / "every-heir.rl"
    shutil.copyfile(store.STORE, path)
    db = relate.Database(str(path))
    try:
        db.execute(
            "MATCH (:Person {id: 'rachel-norman-reed'})-[e:PASSED_TO]->()"
            " SET e.quote = 'spouse-and-descendants'"
        )
    finally:
        db.close()
    graph = Graph.open(path)
    try:
        rows = {(r["quote"], r["era"]): r for r in search.walk(graph, "wife", TODAY)}
    finally:
        graph.close()
    row = rows[("spouse-and-descendants", ERA)]
    assert len(row["shares"]) == 9
    ids = [o["owner"] for o in row["owners"]]
    assert ids == sorted(set(ids)) and len(ids) == 8
    got = {o["owner"]: Fraction(int(o["num"]), int(o["den"])) for o in row["owners"]}
    assert sum(got.values()) == Fraction(1, 2)
    assert got["jc-reed"] == Fraction(1, 8)


def arithmetic(text: str) -> list[str]:
    """The two reduce expressions that multiply along a path and add paths up, with every run
    of whitespace folded to one space."""
    flat = re.sub(r"\s+", " ", text)
    product = re.search(r"reduce\(z = \[h\.num, h\.den\].*?AS part", flat)
    total = re.search(r"reduce\(s = \[0, 1\].*?AS total", flat)
    assert product is not None and total is not None
    return [product.group(0), total.group(0)]


def test_the_arithmetic_is_holdings_own_line_for_line() -> None:
    assert arithmetic(query("questions/law_walk")) == arithmetic(query("holdings"))


def relate_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"} | {"DO_NOT_TRACK": "1"}


def test_relate_cli_and_relate_mcp_return_the_same_rows_and_leave_the_store_alone() -> None:
    """The docs' relate line and the README's MCP config, on the committed store."""
    words = search.terms("wife")
    expected = walk("wife")
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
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
            f"q={words}",
            "--param",
            f'as_of="{TODAY}"',
            query("questions/law_walk"),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=relate_env(),
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    assert [json.loads(line) for line in run.stdout.splitlines() if line.strip()] == expected

    session = Session(readme_server())
    try:
        session.send(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "every-heir-tests", "version": "0"},
            },
        )
        session.notify("notifications/initialized")
        reply = session.read(query("questions/law_walk"), {"q": words, "as_of": TODAY})
    finally:
        session.close()
    assert not reply.get("isError"), reply
    body = json.loads(reply["content"][0]["text"])
    assert body["error"] is None
    assert body["rows"] == expected
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before


def test_the_cli_prints_each_share_and_owner_under_its_statute_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["law-search", "wife", "--asof", TODAY]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0] == "Every Heir law search. Georgia only. Not legal advice."
    assert "words sent: wife" in lines
    assert f"Code of 1863 § 2452(3) [spouse-and-descendants] in {ERA}" in lines
    assert "    jj-reed (J. J. Reed) to rachel-norman-reed (Rachel Norman Reed)  1/2" in lines
    assert f"  owners on {TODAY} whose land passed through those shares:" in lines
    assert "    jc-reed  1/8  J. C. Reed" in lines
    assert "    grandchild-1  1/40  Pranthia Robinson" in lines
    unused = [line for line in lines if line.startswith("  Code of 1863 § 2452(2) [spouse-alone]")]
    assert unused == [f"  Code of 1863 § 2452(2) [spouse-alone] in {ERA}"]
    assert lines[-1] == "Georgia only. Not legal advice."


def test_the_cli_refuses_text_with_no_word_to_search(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["law-search", "+ -", "--asof", TODAY]) == cli.EXIT_USAGE
    assert "no run of two or more letters or digits" in capsys.readouterr().err


def test_the_cli_names_words_relate_refuses(capsys: pytest.CaptureFixture[str]) -> None:
    """Relate's full-text parser takes at most 1024 words."""
    assert cli.main(["law-search", " ".join(["wife"] * 1025), "--asof", TODAY]) == cli.EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.err.startswith("Relate refused the search words: ")
    assert "more than 1024 clauses" in captured.err
    assert captured.out == ""


def test_the_cli_names_no_owners_on_a_date_inside_a_death_range(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["law-search", "wife", "--asof", "1920-06-01"]) == cli.EXIT_DATE_UNCLEAR
    lines = capsys.readouterr().out.splitlines()
    assert (
        "  no owners on 1920-06-01: as_of_unclear: Rachel Norman Reed died in a date range that"
        " includes 1920-06-01, so it is not known whether the share had passed on that date"
    ) in lines
    assert "    jj-reed (J. J. Reed) to rachel-norman-reed (Rachel Norman Reed)  1/2" in lines
    assert not any("whose land passed through" in line for line in lines)


def test_the_cli_names_a_store_it_cannot_open(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "families").mkdir()
    family = f"families/{store.BUNDLED}.json"
    (tmp_path / family).write_bytes((REPO_ROOT / family).read_bytes())
    assert cli.main(["law-search", "wife"], root=tmp_path) == cli.EXIT_FAMILY_REFUSED
    captured = capsys.readouterr()
    assert "the committed store can't be read" in captured.err
    assert captured.out == ""


def try_it_section() -> str:
    text = (REPO_ROOT / "docs" / "try-it.md").read_text(encoding="utf-8")
    return text.split("\n### Walk from the law to the owners\n", 1)[1].split("\n### ", 1)[0]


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
    assert rows == walk("wife", "2026-12-05")


@pytest.mark.parametrize(
    ("words", "as_of", "who"),
    [
        ("wife", "1898-06-01", "J. J. Reed"),
        ("half-blood", "1920-06-01", "Rachel Norman Reed"),
        ("telephone", "1920-06-01", "Rachel Norman Reed"),
    ],
)
def test_the_cli_refuses_the_date_even_when_no_share_is_walked(
    words: str, as_of: str, who: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """J. J. Reed died between 1898 and 1899, so on 1898-06-01 no share cites "wife" at a death
    certainly over, and yet the date has no answer, as in holdings. "telephone" finds no line
    at all, and the date still has no answer."""
    assert cli.main(["law-search", words, "--asof", as_of]) == cli.EXIT_DATE_UNCLEAR
    lines = capsys.readouterr().out.splitlines()
    assert (
        f"no owners on {as_of}: as_of_unclear: {who} died in a date range that includes {as_of},"
        " so it is not known whether the share had passed on that date"
    ) in lines


def test_the_cli_names_a_store_fault_as_the_store_not_the_words(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A store Relate opens but whose full-text index is gone exits 4, not 2."""
    (tmp_path / "families").mkdir()
    (tmp_path / "data").mkdir()
    family = f"families/{store.BUNDLED}.json"
    (tmp_path / family).write_bytes((REPO_ROOT / family).read_bytes())
    path = tmp_path / "data" / "every-heir.rl"
    shutil.copyfile(store.STORE, path)
    db = relate.Database(str(path))
    try:
        db.execute("DROP INDEX quote_text")
    finally:
        db.close()
    pin(tmp_path)
    code = cli.main(["law-search", "wife", "--asof", TODAY], root=tmp_path)
    assert code == cli.EXIT_FAMILY_REFUSED
    captured = capsys.readouterr()
    assert captured.err.startswith("the committed store can't be read: ")
    assert "IndexDoesNotExist" in captured.err
    assert captured.out == ""


def store_root(tmp_path: Path, family_text: str | None = None) -> Path:
    """A repo root holding a copy of the committed store and the family file it was built
    from, or the given text in its place."""
    (tmp_path / "families").mkdir()
    (tmp_path / "data").mkdir()
    family = f"families/{store.BUNDLED}.json"
    text = family_text or (REPO_ROOT / family).read_text(encoding="utf-8")
    (tmp_path / family).write_text(text, encoding="utf-8")
    shutil.copyfile(store.STORE, tmp_path / "data" / "every-heir.rl")
    return tmp_path


def test_the_cli_reads_the_tracts_from_the_store_not_the_family_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The walk runs on the store, so the date check reads the store's tracts too: a family
    file naming another tract doesn't hide Rachel's unclear date."""
    family = (REPO_ROOT / "families" / f"{store.BUNDLED}.json").read_text(encoding="utf-8")
    renamed = family.replace('"reed-premises"', '"other-premises"')
    assert renamed != family
    root = store_root(tmp_path, renamed)
    pin(root)
    code = cli.main(["law-search", "wife", "--asof", "1920-06-01"], root=root)
    assert code == cli.EXIT_DATE_UNCLEAR
    assert "as_of_unclear: Rachel Norman Reed died" in capsys.readouterr().out


def test_the_cli_names_the_first_unclear_tract_by_id_as_holdings_does(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """On a copy with a second tract, a-tract, whose holder Alice also died in 1920, both
    tracts are unclear on 1920-06-01. Holdings names the first tract's people, by id."""
    root = store_root(tmp_path)
    db = relate.Database(str(root / "data" / "every-heir.rl"))
    try:
        db.execute(
            "CREATE (:Person {id: 'alice', name: 'Alice', died_from: date('1920-01-01'),"
            " died_to: date('1920-12-31')})-[:HELD {num: 1, den: 1}]->"
            "(:Tract {id: 'a-tract', name: 'A tract'})"
        )
    finally:
        db.close()
    pin(root)
    code = cli.main(["law-search", "wife", "--asof", "1920-06-01"], root=root)
    assert code == cli.EXIT_DATE_UNCLEAR
    out = capsys.readouterr().out
    assert "as_of_unclear: Alice died in a date range that includes 1920-06-01" in out
    assert "Rachel Norman Reed died in a date range" not in out


def test_the_cli_refuses_a_date_before_the_record_as_holdings_does(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["law-search", "wife", "--asof", "1800-01-01"]) == cli.EXIT_BEFORE_RECORD
    captured = capsys.readouterr()
    assert captured.err == (
        "1800-01-01 is before anything this family file records (its earliest date is"
        " 1883-03-01). Ask for 1883-03-01 or later.\n"
    )
    assert captured.out == ""


def shared_blocks(text: str) -> list[str]:
    """The blocks law_walk.cypher and law_shares.cypher share: unclear and cited, then shares
    and owners, as written, every space and line break included."""
    first = re.search(
        r"COLLECT \{ MATCH \(:Tract\)<-\[:HELD\]-\(g:Person\).*?\} AS cited", text, re.DOTALL
    )
    second = re.search(
        r"COLLECT \{ MATCH \(d:Person\)-\[e:PASSED_TO\]->\(heir:Person\).*?\} AS owners",
        text,
        re.DOTALL,
    )
    assert first is not None and second is not None
    return [first.group(0), second.group(0)]


def test_the_pages_family_half_shares_law_walks_blocks_text_for_text() -> None:
    assert shared_blocks(query("questions/law_shares")) == shared_blocks(
        query("questions/law_walk")
    )


@pytest.mark.parametrize(
    ("text", "as_of"),
    [
        ("wife", TODAY),
        ("children", "1899-12-31"),
        ("wife children", "1920-06-01"),
        *[(t, TODAY) for t in search.TEXTS],
    ],
)
def test_the_family_half_gives_the_walks_rows_for_the_lines_the_search_found(
    text: str, as_of: str
) -> None:
    """The page's two steps, search on the rules store and then law_shares.cypher on the family,
    give what law_walk.cypher gives in one statement, line for line."""
    graph = Graph.open(store.STORE)
    try:
        lines = [{"era": r["era"], "quote": r["quote"]} for r in search.search(graph, text)]
        walked = search.walk(graph, text, as_of)
        family = graph.query(query("questions/law_shares"), lines=lines, as_of=as_of)
    finally:
        graph.close()
    keys = ("era", "quote", "shares", "owners", "unclear")
    assert [{k: r[k] for k in keys} for r in family] == [{k: r[k] for k in keys} for r in walked]


def test_the_family_half_finds_nothing_for_an_era_or_line_the_family_does_not_hold() -> None:
    graph = Graph.open(store.STORE)
    try:
        none = graph.query(query("questions/law_shares"), lines=[], as_of=TODAY)
        rows = graph.query(
            query("questions/law_shares"),
            lines=[
                {"era": "no-such-era", "quote": "spouse-and-descendants"},
                {"era": ERA, "quote": "no-such-quote"},
                {"era": ERA, "quote": "spouse-and-descendants"},
            ],
            as_of=TODAY,
        )
    finally:
        graph.close()
    assert none == []
    assert [(r["era"], r["quote"], len(r["shares"]), len(r["owners"])) for r in rows] == [
        ("no-such-era", "spouse-and-descendants", 0, 0),
        (ERA, "no-such-quote", 0, 0),
        (ERA, "spouse-and-descendants", 1, 8),
    ]


def test_the_docs_sentence_on_the_pages_walk_is_what_the_page_runs() -> None:
    flat = " ".join(try_it_section().split())
    assert (
        "it searches its rules store, then runs `cypher/questions/law_shares.cypher`, which shares"
        " these blocks text for text, on that family for today's date."
    ) in flat
    engine = (REPO_ROOT / "web" / "src" / "engine" / "search.ts").read_text(encoding="utf-8")
    worker = (REPO_ROOT / "web" / "src" / "engine" / "relate.worker.ts").read_text(encoding="utf-8")
    ui = (REPO_ROOT / "web" / "src" / "ui" / "LawSearch.tsx").read_text(encoding="utf-8")
    assert "'questions/law_shares'" in engine and "walkLines(walked['db']" in worker
    assert "asof: today" in ui and 'defaultValue="wife"' in ui
