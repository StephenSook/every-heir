"""Keep the agent guide aligned with the store and the README."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

from everyheir.rules import REPO_ROOT
from everyheir.store import relate_cli
from test_mcp_door import readme_server

AGENTS = REPO_ROOT / "AGENTS.md"
README = REPO_ROOT / "README.md"
INSTALL = "relate skill install --agent claude-code"
FENCE = re.compile(r"^```([^`\n]*)\n(.*?)^```$", re.MULTILINE | re.DOTALL)
READ_ONLY = ["--database", "data/every-heir.rl", "--read-only", "--mode", "jsonl"]
EXIT_PROBES: dict[tuple[str, int], list[list[str]]] = {
    ("relate", 0): [
        [*READ_ONLY, "MATCH (n) RETURN count(n) AS n"],
        [*READ_ONLY, "MATCH (t:Tract {id: 'no-such-tract'}) RETURN t.id"],
    ],
    ("relate", 1): [["--database", "data/nope.rl", "--read-only", "--mode", "jsonl", "RETURN 1"]],
    ("relate", 2): [["--no-such-flag"]],
    ("relate", 6): [
        [*READ_ONLY, "MATCH (t:Tract {id: 'reed-premises'}) SET t.probe = 1 RETURN t.id"],
        [*READ_ONLY, "MATCH (n RETURN n"],
        [
            *READ_ONLY,
            "--safe",
            "--param",
            "tract=reed-premises",
            "--param",
            'as_of="1920-12-31"',
            (REPO_ROOT / "cypher/holdings.cypher").read_text(encoding="utf-8"),
        ],
    ],
    ("relate", 7): [
        [*READ_ONLY, "--timeout", "0.001", "UNWIND range(1, 200000000) AS x RETURN sum(x) AS s"]
    ],
    ("everyheir holdings", 0): [["--family", "reed-v-norman", "--asof", "1920-12-31"]],
    ("everyheir holdings", 1): [["--family", "brittain-bros-v-davis", "--asof", "2000-01-01"]],
    ("everyheir holdings", 2): [
        ["--family", "nobody", "--asof", "1920-12-31"],
        ["--family", "reed-v-norman", "--asof", "12/31/1920"],
    ],
    ("everyheir holdings", 3): [["--family", "reed-v-norman", "--asof", "1899-06-01"]],
    ("everyheir holdings", 5): [["--family", "reed-v-norman", "--asof", "1883-02-28"]],
    ("everyheir law-search", 0): [["wife", "--asof", "2026-12-05"], ["telephone"]],
    ("everyheir law-search", 2): [["+ -", "--asof", "2026-12-05"], ["--asof", "12/31/1920"]],
    ("everyheir law-search", 3): [["wife", "--asof", "1920-06-01"]],
    ("everyheir law-search", 5): [["wife", "--asof", "1800-01-01"]],
    ("everyheir route", 0): [["--asof", "2026-12-05"]],
    ("everyheir route", 2): [["--tract", "nowhere", "--asof", "2026-12-05"]],
    ("everyheir route", 3): [["--asof", "1920-06-01"]],
    ("everyheir route", 5): [["--asof", "1800-01-01"]],
}
# No committed family is one the loader refuses, so exit 4 is probed in
# test_a_family_file_the_loader_refuses_exits_4 with the loader made to refuse, and for law-search
# and route on a copied store in tests/test_law_walk.py and tests/test_owner_route.py.
UNPROBED_EXITS = {("everyheir holdings", 4), ("everyheir law-search", 4), ("everyheir route", 4)}


# A code `everyheir holdings` prints that docs/refusals.json does not list, with the call that
# prints it. AGENTS.md may name it only because this call produces it.
CLI_ONLY_CODES = {"as_of_unclear": ["--family", "reed-v-norman", "--asof", "1899-06-01"]}


def refusal_codes() -> set[str]:
    catalog = json.loads((REPO_ROOT / "docs/refusals.json").read_text(encoding="utf-8"))
    return {entry["code"] for entry in catalog["refusals"]}


def run_cli(command: str, args: list[str]) -> subprocess.CompletedProcess[str]:
    executable = ["relate"] if command == "relate" else ["uv", "run", "--frozen", "everyheir"]
    if command.startswith("everyheir "):
        executable.append(command.split(" ", 1)[1])
    env = os.environ.copy()
    env.pop("RELATE_PREVIEW", None)
    env["DO_NOT_TRACK"] = "1"
    return subprocess.run(
        [*executable, *args], cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=120
    )


def printed_codes(stdout: str) -> set[str]:
    """The codes a holdings run prints: each indented `code: reason` line under a death that ends
    in `refused` or `not replayed`, and a `no owners on DATE: code: reason` line. Other indented
    lines (shares, `assumed:`) are not codes."""
    codes: set[str] = set()
    in_refusal = False
    for line in stdout.splitlines():
        if line.startswith("  ") and not line.startswith("    "):
            in_refusal = line.endswith(": refused") or line.endswith(": not replayed")
        elif in_refusal and (match := re.match(r" {4}([a-z][a-z0-9]*(?:_[a-z0-9]+)+): ", line)):
            codes.add(match[1])
        elif not line.startswith("    "):
            in_refusal = False
    codes |= set(re.findall(r"(?m)^no owners on \S+: ([a-z][a-z0-9]*(?:_[a-z0-9]+)+): ", stdout))
    return codes


def test_agent_exit_table_matches_probes() -> None:
    guide = AGENTS.read_text(encoding="utf-8")
    _, heading, tail = guide.partition("## Exit codes\n")
    assert heading, "AGENTS.md needs an Exit codes section"
    section = tail.split("\n## ", 1)[0]
    table = [line.strip() for line in section.splitlines() if line.lstrip().startswith("|")]
    assert table[:2] == ["| Command | Exit | Meaning | What to do |", "| --- | --- | --- | --- |"]
    rows: set[tuple[str, int]] = set()
    for line in table[2:]:
        match = re.fullmatch(r"\| `([^`]+)` \| ([0-9]+) \| [^|]+ \| [^|]+ \|", line)
        assert match, line
        row = (match[1], int(match[2]))
        assert row not in rows, f"Duplicate exit row: {row}"
        rows.add(row)
    assert rows == EXIT_PROBES.keys() | UNPROBED_EXITS


@pytest.mark.parametrize(("command", "exit_code"), EXIT_PROBES)
def test_agent_exit_codes(command: str, exit_code: int) -> None:
    for args in EXIT_PROBES[(command, exit_code)]:
        run = run_cli(command, args)
        output = run.stdout + run.stderr
        assert run.returncode == exit_code, (run.args, output)
        if command == "relate" and exit_code in {6, 7}:
            error = json.loads(run.stdout)["error"]
            assert error["exit_code"] == exit_code
            assert error["retryable"] is False
        if command == "everyheir holdings" and exit_code == 1:
            printed = printed_codes(run.stdout)
            assert printed, output
            assert printed <= refusal_codes() | CLI_ONLY_CODES.keys()


def test_agent_refusal_codes_are_in_the_catalog_or_printed() -> None:
    guide = AGENTS.read_text(encoding="utf-8")
    named = set(re.findall(r"`([a-z][a-z0-9]*(?:_[a-z0-9]+)+)`", guide))
    non_refusals = {"as_of", "read_cypher", "figure_kind"}
    assert named - non_refusals <= refusal_codes() | CLI_ONLY_CODES.keys()
    for code, args in CLI_ONLY_CODES.items():
        run = run_cli("everyheir holdings", args)
        assert run.returncode == 3, run.stdout + run.stderr
        assert code in printed_codes(run.stdout), run.stdout


def test_agent_commands_match_readme_lines() -> None:
    guide = AGENTS.read_bytes().decode("utf-8")
    readme = README.read_bytes().decode("utf-8")
    readme_lines = {line for fence in FENCE.finditer(readme) for line in fence[2].split("\n")}
    commands = [
        line
        for fence in FENCE.finditer(guide)
        if fence[1] == "bash"
        for line in fence[2].removesuffix("\n").split("\n")
    ]
    assert len(commands) >= 2
    for command in commands:
        assert command.strip()
        assert command in readme_lines


def test_agent_mcp_config_matches_readme() -> None:
    guide = AGENTS.read_text(encoding="utf-8")
    configs = [fence[2] for fence in FENCE.finditer(guide) if fence[1] == "json"]
    assert len(configs) == 1
    assert json.loads(configs[0]) == {"mcpServers": {"every-heir": readme_server()}}


def test_agent_schema_names_are_in_the_ontology() -> None:
    guide = AGENTS.read_text(encoding="utf-8")
    _, heading, tail = guide.partition("## Schema\n")
    assert heading
    schema = tail.split("\n## ", 1)[0]
    named = set(re.findall(r"`([^`\n]+)`", schema))
    ontology = (REPO_ROOT / "ontology/every-heir.yaml").read_text(encoding="utf-8")
    defined = set(re.findall(r"^    (?:label|type): (\w+)$", ontology, re.MULTILINE))
    required = {
        "Person",
        "Tract",
        "Rule",
        "Quote",
        "CHILD_OF",
        "MARRIED",
        "DIED_WITH",
        "HELD",
        "PASSED_TO",
        "SETTLED_UNDER",
        "QUOTES",
    }
    assert required <= named <= defined


def test_agent_guide_links_refusals_and_uses_plain_punctuation() -> None:
    guide = AGENTS.read_text(encoding="utf-8")
    assert re.search(r"\[[^\]\n]+\]\(docs/refusals\.md\)", guide)
    assert (REPO_ROOT / "docs/refusals.md").is_file()
    assert not re.search(r"[\u2013\u2014\u2018-\u201f]", guide)


def test_research_leak_guard_accepts_the_guide() -> None:
    run = subprocess.run(
        ["bash", "scripts/research_leak_guard.sh"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stdout + run.stderr


def test_readme_skill_install_and_check_use_a_temporary_home(tmp_path: Path) -> None:
    readme = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    _, heading, tail = readme.partition("An unknown tract id prints nothing")
    assert heading
    section = tail.split("\n### ", 1)[0]
    assert [
        fence[2] for fence in FENCE.finditer(section) if fence[1] == "bash" and INSTALL in fence[2]
    ] == [f"{INSTALL}\n"]

    cli = relate_cli()
    for action in ("install", "check"):
        run = subprocess.run(
            [cli, "skill", action, "--agent", "claude-code"],
            cwd=REPO_ROOT,
            env={"HOME": str(tmp_path), "DO_NOT_TRACK": "1"},
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert run.returncode == 0, run.stdout + run.stderr
        assert (tmp_path / ".claude/skills/relate/SKILL.md").is_file()


def test_the_holdings_section_runs_the_unclear_check_first() -> None:
    """On a date inside a death's range, holdings.cypher still returns rows, while
    `everyheir holdings` refuses as_of_unclear. The guide runs the same check first."""
    guide = AGENTS.read_text(encoding="utf-8")
    section = guide.split("\n## Holdings\n", 1)[1].split("\n## ", 1)[0]
    assert "[cypher/holdings_unclear.cypher](cypher/holdings_unclear.cypher)" in section
    assert section.index("holdings_unclear.cypher") < section.index("(cypher/holdings.cypher)")
    assert "as_of_unclear" in section
    assert "first `cypher/holdings_unclear.cypher`, then `cypher/holdings.cypher`" in section


def test_the_holdings_guidance_names_the_earliest_record_and_the_retry_boundary() -> None:
    """The raw queries answer before the family file's earliest record, where the CLI exits 5.
    A death range's last day already counts as after the death, so a retry may use it."""
    guide = " ".join(AGENTS.read_text(encoding="utf-8").split())
    section = guide.split("## Holdings", 1)[1].split(" ## ", 1)[0]
    assert "earliest record" in section and "exits 5" in section
    assert "on or after its last day" in section
    unclear = run_cli("everyheir holdings", ["--family", "reed-v-norman", "--asof", "1899-12-31"])
    assert unclear.returncode == 0, unclear.stdout
    early = run_cli("everyheir holdings", ["--family", "reed-v-norman", "--asof", "1883-02-28"])
    assert early.returncode == 5 and "earliest" in early.stderr + early.stdout


def test_a_family_file_the_loader_refuses_exits_4(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each holdings verdict has its own exit code. A family file the loader refuses is 4."""
    from everyheir import cli
    from everyheir.families import FamilyError

    def refuse(*_: object) -> None:
        raise FamilyError("test fixture: a family file the loader refuses")

    monkeypatch.setattr(cli, "load_family", refuse)
    code = cli.main(["holdings", "--family", "reed-v-norman", "--asof", "1920-12-31"])
    assert code == 4
    assert "family file refused by the loader" in capsys.readouterr().err


def test_every_holdings_exit_code_is_listed_in_the_refusals_page() -> None:
    page = (REPO_ROOT / "docs" / "refusals.md").read_text(encoding="utf-8")
    section = page.split("## Exit codes of everyheir holdings", 1)[1]
    for code in range(6):
        assert f"| {code} |" in section, code


def test_the_entry_steps_ask_the_eligibility_question_before_each_child_link() -> None:
    """The entry tools take a child link as given, so the agent asks the question the apps ask
    and stops with inheritance_unconfirmed unless the answer is yes."""
    guide = " ".join(AGENTS.read_text(encoding="utf-8").split())
    section = guide.split("## Enter a family", 1)[1].split(" ## ", 1)[0]
    assert "(docs/family-format.md#before-each-child-link-required)" in section
    assert "inheritance_unconfirmed" in section
    # The question comes before the link, not after it is saved.
    assert section.index("before-each-child-link-required") < section.index("**add_child_link**")
    # An unanswered question could change every share, so nothing is settled or read.
    assert (
        "If the person doesn't know, report `inheritance_unconfirmed` and stop. Don't call"
        " **settle_all** or **read_holdings**, because that child could change every share."
        in section
    )
    # A child left out through one parent can still inherit through the other.
    assert (
        "On a no, don't make that link, and say no share passes to the child through that parent."
        in section
    )
    # The question's step comes before settling, and a yes is what links the child.
    # Where the instructions sit in the text, not the numbers typed beside them.
    asked = section.index("before-each-child-link-required")
    assert asked < section.index("Call **settle_all**")
    assert asked < section.index("On a yes, call **add_child_link**.")
    assert section.index("On a yes, call **add_child_link**.") < section.index(
        "Call **settle_all**"
    )
    doc = (REPO_ROOT / "docs/family-format.md").read_text(encoding="utf-8")
    assert "\n### Before each child link (required)\n" in doc


def test_the_settle_step_asks_for_every_death_in_order_and_says_what_a_short_list_does() -> None:
    """settle_all settles only the deaths it is given, in the order given. The guide asks for every
    death in the order they died, and says what a short list does. Both are checked on the real
    tools. The tools are frozen for the model test, and 10 of its 30 recorded arm B runs list fewer
    deaths than they entered, so the entry server can't refuse a short list without changing the
    registered replies (tests/test_mcp_server.py::test_mcp_replays_all_arm_b_runs)."""
    from everyheir.modeltest import tools
    from everyheir.rules import load_rules

    guide = " ".join(AGENTS.read_text(encoding="utf-8").split())
    section = guide.split("## Enter a family", 1)[1].split(" ## ", 1)[0]
    assert (
        "Call **settle_all** once after you enter the facts, with `deaths` set to the id of every"
        " person you entered with a death, in the order they died. It settles only the deaths you"
        " list, and nothing tells you if one is missing. After a refused death it settles no more,"
        " so the order can decide which deaths settle. If the record doesn't show who died first,"
        " list them by the first day each death could have happened, and tell the person the order"
        " is a guess." in section
    )

    def person(pid: str, died: str | None = None, alive_on: str | None = None) -> dict[str, Any]:
        return {
            "id": pid,
            "name": pid,
            "sex": None,
            "born_from": None,
            "born_to": None,
            "died_from": died,
            "died_to": died,
            "alive_on": alive_on,
        }

    def read(
        people: list[dict[str, Any]],
        links: list[tuple[str, str]],
        firsts: list[str],
        deaths: list[str],
        as_of: str,
    ) -> dict[str, Any]:
        session = tools.Session(load_rules())
        try:
            for args in people:
                assert session.call("add_person", args) == {"ok": True}
            for child, parent in links:
                assert session.call("add_child_link", {"child": child, "parent": parent}) == {
                    "ok": True
                }
            for first in firsts:
                owner = {"person": first, "tract": "t", "tract_name": "t", "num": 1, "den": 2}
                if len(firsts) == 1:
                    owner["den"] = 1
                assert session.call("set_first_owner", owner) == {"ok": True}
            assert session.call("settle_all", {"deaths": deaths})["ok"] is True
            return session.call("read_holdings", {"tract": "t", "as_of": as_of})
        finally:
            session.close()

    def owners(reply: dict[str, Any]) -> dict[str, tuple[str, bool]]:
        return {o["owner"]: (o["share"], o["died_with_estate_unsettled"]) for o in reply["owners"]}

    # A holder who died in 2000, a child who died in 2001 and a grandchild alive in 2002.
    family = [
        person("h", "2000-06-01"),
        person("c", "2001-06-01"),
        person("g", alive_on="2002-01-01"),
    ]
    links = [("c", "h"), ("g", "c")]
    # A short list answers ok, and on a later date the dead child still holds the land.
    assert owners(read(family, links, ["h"], ["h"], "2003-01-01")) == {"c": ("1/1", True)}
    assert owners(read(family, links, ["h"], ["h", "c"], "2003-01-01")) == {"g": ("1/1", False)}
    # A death of someone who holds no share yet waits for one, so the child listed first still
    # settles after the holder.
    assert owners(read(family, links, ["h"], ["c", "h"], "2003-01-01")) == {"g": ("1/1", False)}

    # Two first holders. a died in 2000 and has a child; b died in 2001 with no heir in scope, so
    # b's death is refused. Listed in the order they died, a's death settles and a 2000 date reads.
    pair = [
        person("a", "2000-06-01"),
        person("b", "2001-06-01"),
        person("k", alive_on="2002-01-01"),
    ]
    in_order = read(pair, [("k", "a")], ["a", "b"], ["a", "b"], "2000-06-02")
    assert owners(in_order) == {"b": ("1/2", False), "k": ("1/2", False)}
    # Reversed, b's refusal comes first and stops a's death, so the same date is refused.
    reversed_order = read(pair, [("k", "a")], ["a", "b"], ["b", "a"], "2000-06-02")
    assert "earlier_death_refused" in {r["code"] for r in reversed_order["refused"]}


def test_the_entry_tool_limits_are_written_down_and_true() -> None:
    """The entry tools are fixed for the model test. AGENTS.md names each limit and what to do
    instead, and two of them are checked here against the real tools."""
    from everyheir.mcp_server import _tool_result
    from everyheir.modeltest import tools
    from everyheir.rules import load_rules

    guide = " ".join(AGENTS.read_text(encoding="utf-8").split())
    limits = guide.split("### What the entry tools don't do", 1)[1].split(" ## ", 1)[0]
    for words in (
        "A refused death doesn't make the whole reply a refusal",
        "leaves out a death of someone who never held a share",
        "it settles no more deaths: each death it hasn't reached comes back as"
        " `earlier_death_refused`",
        "refuses every date from the first day of that death's range",
        "a refused death with no date stops every date",
        "doesn't check the earliest record you entered",
        "settles only the deaths in its `deaths` list, and answers ok for a short list",
        "on a date after it **read_holdings** can show that person still holding their share",
        "nothing says the death wasn't listed. List every death, in the order they died.",
    ):
        assert words in limits, words
    assert "It gives no statute line or source." in guide

    session = tools.Session(load_rules())
    try:
        undated = {"sex": None, "born_from": None, "born_to": None, "alive_on": None}
        holder = {
            "id": "h",
            "name": "holder",
            **undated,
            "died_from": "2010-06-01",
            "died_to": "2010-06-01",
            "born_from": "1970-01-01",
            "born_to": "1970-01-01",
        }
        assert session.call("add_person", holder) == {"ok": True}
        owner = {"person": "h", "tract": "t", "tract_name": "t", "num": 1, "den": 1}
        assert session.call("set_first_owner", owner) == {"ok": True}
        reply = session.call("settle_all", {"deaths": ["h"]})
        # A childless holder is refused inside deaths, and the tool reply is not an error.
        assert reply["deaths"][0]["refused"] and _tool_result(reply)["isError"] is False
        early = session.call("read_holdings", {"tract": "t", "as_of": "1800-01-01"})
        assert [(o["owner"], o["share"]) for o in early["owners"]] == [("h", "1/1")]
    finally:
        session.close()


def test_the_more_questions_section_names_real_files_parameters_columns_and_commands() -> None:
    """Each query the section names exists, takes the parameters it says, returns the columns it
    names on the store it names, and each command it gives is one docs/try-it.md runs."""
    guide = " ".join(AGENTS.read_text(encoding="utf-8").split())
    section = guide.split("## More questions", 1)[1].split(" ## ", 1)[0]
    try_it = (REPO_ROOT / "docs" / "try-it.md").read_text(encoding="utf-8")
    from everyheir import search
    from everyheir.cypher import query
    from everyheir.engine import Graph

    law, route, court = (
        "cypher/questions/law_walk.cypher",
        "cypher/questions/owner_route.cypher",
        "cypher/court/court_check.cypher",
    )
    for path in (law, route, court):
        assert f"]({path})" in section and (REPO_ROOT / path).is_file(), path
    params = {
        path: set(re.findall(r"\$(\w+)", (REPO_ROOT / path).read_text()))
        for path in (law, route, court)
    }
    assert params == {law: {"q", "as_of"}, route: {"tract", "as_of"}, court: set()}
    assert "takes no parameters" in section
    graph = Graph.open(REPO_ROOT / "data" / "every-heir.rl")
    try:
        walked = graph.query(
            query("questions/law_walk"), q=search.terms("wife"), as_of="2026-12-05"
        )
        routes = graph.query(
            query("questions/owner_route"), tract="reed-premises", as_of="2026-12-05"
        )
    finally:
        graph.close()
    assert {"shares", "owners", "unclear"} <= set(walked[0]) and "steps" in routes[0]
    court_graph = Graph.open(REPO_ROOT / "data" / "court-families.rl")
    try:
        checked = court_graph.query(query("court/court_check"))
    finally:
        court_graph.close()
    assert {r["verdict"] for r in checked} <= {"matched", "mismatched", "refused"}
    for command in (
        "uv run everyheir law-search wife --asof 2026-12-05",
        "uv run everyheir route --asof 2026-12-05",
    ):
        assert f"`{command}`" in section and command in try_it, command
    assert "data/court-families.rl" not in json.dumps(readme_server())
    assert search.terms("Widow's PART") == "widow part" and search.terms("12") == "12"
    # The instructions an agent acts on, word for word, each tied to the code above or below.
    for sentence in (
        "with `q` set to the words to find and `as_of` to a date.",
        "Send runs of two or more letters or digits, lowercased and joined by spaces.",
        "If `unclear` names anyone, report `as_of_unclear` and no owners.",
        "check an early date with `everyheir route` first, since these queries don't know the"
        " family file's earliest record.",
        "with `tract` and `as_of`.",
        "Report the route as written, never as a legal relationship such as step or half blood,"
        " and never as the reason an owner holds a share.",
        "An owner with no route of 30 links or fewer has no `steps`.",
        "A row's `decided` is true only for a figure the court decided (`figure_kind` court or"
        " claim_upheld).",
        "Report the verdict with the figure's kind.",
    ):
        assert sentence in section, sentence
    check = (REPO_ROOT / court).read_text(encoding="utf-8")
    assert "kind IN ['court', 'claim_upheld'] AS decided" in check
    assert {r["figure_kind"] for r in checked if r["decided"]} <= {"court", "claim_upheld"}
    table = guide.split("## Exit codes", 1)[1].split(" ## ", 1)[0]
    for command in ("law-search", "route"):
        row = re.search(rf"\| `everyheir {command}` \| 3 \| ([^|]+) \|", table)
        assert row is not None and row[1].startswith("No owners are printed."), command


def test_the_guide_says_the_web_page_answers_a_refused_date_differently() -> None:
    """After a refused death the web page can still show the dead person holding their share,
    marked "estate not worked out" (the land bar's owner label and the what-if's tag), where the
    CLI and read_holdings refuse the date. The bullet follows the one on read_holdings' refusals,
    so "such a date" is a date that bullet refuses."""
    guide = " ".join(AGENTS.read_text(encoding="utf-8").split())
    limits = guide.split("### What the entry tools don't do", 1)[1].split(" ## ", 1)[0]
    refuses = "After a death is refused, **read_holdings** refuses every date from the first day"
    web = (
        "The web page can answer such a date where these tools refuse it: it can show a person"
        ' whose death was refused still holding their share, marked "estate not worked out".'
        " `everyheir holdings` and **read_holdings** list no owners for that date, so report"
        " their refusal, never an owner the web page shows."
    )
    assert refuses in limits and web in limits
    assert limits.index(refuses) < limits.index(web)
    ui = REPO_ROOT / "web" / "src" / "ui"
    assert "estate not worked out" in (ui / "LandBar.tsx").read_text(encoding="utf-8")
    assert "Estate not worked out" in (ui / "WhatIf.tsx").read_text(encoding="utf-8")
    # The CLI's side is the exit-code table's row 1 for holdings.
    assert (
        "| `everyheir holdings` | 1 | No owners are printed. A death on or before the date was"
        " refused" in AGENTS.read_text(encoding="utf-8")
    )
