"""docs/mcp-session-real.md is one real agent session over Relate's MCP server: its raw stream
says which model ran, with no API key and only the two Relate tools, the tools the page names are
the ones the stream shows it calling, the answer the page shows is the stream's own final message,
and every share in that answer is the committed store's holdings on 1920-12-31 and agrees with
FACTS."""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections import Counter
from fractions import Fraction
from typing import Any

from everyheir import store
from everyheir.cypher import query
from everyheir.rules import REPO_ROOT

PAGE = REPO_ROOT / "docs" / "mcp-session-real.md"
FACTS = REPO_ROOT / "facts" / "FACTS.json"
TOOLS = {"mcp__every-heir__get_schema", "mcp__every-heir__read_cypher"}


def page() -> str:
    return PAGE.read_text(encoding="utf-8")


def fenced(language: str) -> str:
    found = re.search(rf"(?ms)^````{language}\n(.*?)\n````$", page())
    assert found is not None, language
    return found.group(1)


def stream() -> list[dict[str, Any]]:
    return [json.loads(line) for line in fenced("jsonl").splitlines()]


def calls(events: list[dict[str, Any]]) -> list[str]:
    return [
        part["name"]
        for event in events
        if event.get("type") == "assistant"
        for part in event["message"]["content"]
        if part["type"] == "tool_use"
    ]


def final_text(events: list[dict[str, Any]]) -> str:
    texts: list[str] = [
        part["text"]
        for event in events
        if event.get("type") == "assistant"
        for part in event["message"]["content"]
        if part["type"] == "text"
    ]
    assert texts
    return texts[-1]


def answer_shares(text: str) -> dict[str, Fraction]:
    """Owner to share, from the answer's table rows: | name | **n/d** | ..."""
    rows = re.findall(r"(?m)^\| ([^|]+?) \| \*\*(\d+)/(\d+)\*\* \|", text)
    return {name: Fraction(int(n), int(d)) for name, n, d in rows}


def store_holdings() -> dict[str, Fraction]:
    run = subprocess.run(
        [
            store.relate_cli(),
            "--database",
            "data/every-heir.rl",
            "--read-only",
            "--no-safe",
            "--mode",
            "jsonl",
            "--max-rows",
            "0",
            "--param",
            "tract=reed-premises",
            "--param",
            'as_of="1920-12-31"',
            query("holdings"),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env={k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"} | {"DO_NOT_TRACK": "1"},
        timeout=60,
        check=True,
    )
    rows = [json.loads(line) for line in run.stdout.splitlines()]
    return {row["name"]: Fraction(int(row["num"]), int(row["den"])) for row in rows}


def fact(key: str) -> Any:
    return json.loads(FACTS.read_text(encoding="utf-8"))["facts"][key]["value"]


def test_the_header_shows_the_model_no_api_key_and_only_relates_tools() -> None:
    events = stream()
    init = next(e for e in events if e.get("subtype") == "init")
    assert init["model"] == "claude-sonnet-5-5"
    assert init["apiKeySource"] == "none"
    assert set(init["tools"]) == TOOLS
    assert init["mcp_servers"] == [
        {"name": "every-heir", "status": "connected", "source": "dynamic"}
    ]
    assert (
        f"`{init['model']}`" in page()
        and f"`{init['claude_code_version']} (Claude Code)`" in page()
    )
    result = events[-1]
    assert result["type"] == "result" and result["subtype"] == "success" and not result["is_error"]


def test_the_page_names_the_tools_the_stream_called() -> None:
    called = Counter(calls(stream()))
    assert set(called) <= TOOLS
    assert called == Counter({"mcp__every-heir__get_schema": 1, "mcp__every-heir__read_cypher": 3})
    assert "1. `mcp__every-heir__get_schema`, once" in page()
    assert "2. `mcp__every-heir__read_cypher`, three times" in page()


def test_the_answer_shown_is_the_streams_final_message() -> None:
    assert fenced("markdown") == final_text(stream())


def test_every_share_in_the_answer_is_the_stores_and_agrees_with_facts() -> None:
    claimed = answer_shares(final_text(stream()))
    held = store_holdings()
    assert sorted(claimed.values()) == sorted(held.values())
    for name, share in held.items():
        if name.startswith("a son of "):
            # The store names this owner only by role. The answer describes him in its own words.
            role = [s for n, s in claimed.items() if "first marriage" in n]
            assert role == [share], name
        else:
            assert claimed[name] == share, name
    assert len(claimed) == fact("reed.owners")
    assert min(claimed.values()) == Fraction(fact("reed.smallest_share"))
    assert claimed["J. C. Reed"] == Fraction(fact("reed.two_line_share"))


def test_no_local_home_path_is_left() -> None:
    text = page()
    assert "/Users/" not in text
    assert "-Users-" not in text
    assert ".claude/projects" not in text
    # The session's own temporary folder is shortened too, and the page says so.
    assert "/private/tmp/" not in text
    assert "/tmp/claude-" not in text
    assert "--mcp-config [temp folder]/mcp-relate-only.json" in text
    assert "the `--mcp-config` file's temporary folder is shown as `[temp folder]`" in text
    assert "/tmp/cc-socks/" not in text
    assert '"messaging_socket_path":"[local socket]"' in text
    assert "the session's messaging socket as `[local socket]`" in text


EXCERPT = (
    "| J. C. Reed | **5/8** | 1/2 | 1/8 |",
    "The shares add up to 1.",
    "J. C. Reed inherits twice because he is a child of both J. J. and Rachel.",
)


def test_the_readme_and_the_judge_guide_link_the_session_with_its_own_lines() -> None:
    """Ask the store yourself and step 3 of the judge guide link this page and quote three lines
    of the session's final message, unchanged."""
    answer = fenced("markdown").splitlines()
    for line in EXCERPT:
        assert line in answer, line
    readme = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    section = readme.split("An unknown tract id prints nothing", 1)[1].split("\n### ", 1)[0]
    judges = (REPO_ROOT / "docs" / "JUDGES.md").read_text(encoding="utf-8")
    step = judges.split("## 3. Ask the store yourself", 1)[1].split("\n## ", 1)[0]
    for text, link in ((section, "(mcp-session-real.md)"), (step, "(mcp-session-real.md)")):
        assert link in text
        block = re.search(r"```text\n(.*?)\n```", text.split(link, 1)[1], flags=re.S)
        assert block is not None
        assert tuple(block.group(1).splitlines()) == EXCERPT
