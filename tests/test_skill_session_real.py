"""docs/skill-session-real.md is one real Claude Code session that used the repo's own skill,
skills/every-heir/SKILL.md, loaded through .claude-plugin/plugin.json. Its raw stream says which
model ran, with no API key, the skill and Bash as its only tools and no MCP server. The skill was
the first call, Bash ran only `uv run everyheir holdings` (the one other command was refused and
never ran), the answer shown is the stream's own final message, and the shares and refusals in it
are the committed exports'."""

from __future__ import annotations

import json
import re
from fractions import Fraction
from typing import Any

from everyheir.rules import REPO_ROOT

PAGE = REPO_ROOT / "docs" / "skill-session-real.md"
SKILL = REPO_ROOT / "skills" / "every-heir" / "SKILL.md"
PLUGIN = REPO_ROOT / ".claude-plugin" / "plugin.json"
HOLDINGS = "uv run everyheir holdings --family "


def page() -> str:
    return PAGE.read_text(encoding="utf-8")


def fenced(language: str) -> str:
    found = re.search(rf"(?ms)^````{language}\n(.*?)\n````$", page())
    assert found is not None, language
    return found.group(1)


def stream() -> list[dict[str, Any]]:
    return [json.loads(line) for line in fenced("jsonl").splitlines()]


def tool_uses(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        part
        for event in events
        if event.get("type") == "assistant"
        for part in event["message"]["content"]
        if part["type"] == "tool_use"
    ]


def answer() -> str:
    texts: list[str] = [
        part["text"]
        for event in stream()
        if event.get("type") == "assistant"
        for part in event["message"]["content"]
        if part["type"] == "text"
    ]
    assert texts
    return texts[-1]


def export(family: str) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(
        (REPO_ROOT / "data" / "export" / f"{family}.json").read_text(encoding="utf-8")
    )
    return doc


def test_the_skill_names_itself_and_the_plugin_brings_it() -> None:
    text = SKILL.read_text(encoding="utf-8")
    front = text.split("---\n", 2)[1]
    assert "name: every-heir\n" in front
    assert "description: " in front and "not legal advice" in front.lower()
    assert "uv run everyheir holdings --family <family id> --asof <YYYY-MM-DD>" in text
    assert "Don't open `families/held-out-answers.json`" in text
    assert json.loads(PLUGIN.read_text(encoding="utf-8"))["name"] == "every-heir"


def test_the_header_shows_the_model_no_api_key_the_skill_and_only_bash_and_skill() -> None:
    events = stream()
    init = next(e for e in events if e.get("type") == "system" and e.get("subtype") == "init")
    assert init["model"] == "claude-sonnet-5-5"
    assert f"- Model: `{init['model']}`" in page()
    assert init["apiKeySource"] == "none"
    assert init["tools"] == ["Bash", "Skill"]
    assert init["mcp_servers"] == []
    assert "every-heir:every-heir" in init["skills"]
    (ours,) = [p for p in init["plugins"] if p["name"] == "every-heir"]
    assert ours["version"] == json.loads(PLUGIN.read_text(encoding="utf-8"))["version"]
    assert all(p["path"] == "builtin" for p in init["plugins"] if p is not ours)


def test_the_skill_came_first_and_bash_ran_only_the_holdings_command() -> None:
    events = stream()
    uses = tool_uses(events)
    assert uses[0]["name"] == "Skill" and uses[0]["input"]["skill"] == "every-heir:every-heir"
    denied = {d["tool_use_id"] for d in events[-1]["permission_denials"]}
    ran = [u["input"]["command"] for u in uses if u["name"] == "Bash" and u["id"] not in denied]
    assert ran == [
        "uv run everyheir holdings --family roach-v-roach --asof 1998-09-13",
        "uv run everyheir holdings --family bell-v-carter --asof 2026-12-04",
    ]
    assert len(denied) == 1
    for command in ran:
        assert f"`{command}`" in page()


def test_the_answer_shown_is_the_streams_final_message() -> None:
    assert fenced("markdown") == answer()


def test_every_roach_share_in_the_answer_is_the_exports() -> None:
    doc = export("roach-v-roach")
    owners = {
        row["owner"]: Fraction(int(row["num"]), int(row["den"]))
        for row in doc["expected"]["1998-09-13"]
    }
    shown = {
        owner: Fraction(share)
        for owner, share in re.findall(r"(?m)^\| (roach-[\w-]+) \| (\d+/\d+) \|", answer())
    }
    assert shown == owners
    assert sum(shown.values()) == 1


def test_bell_is_refused_with_the_exports_reasons() -> None:
    (death,) = export("bell-v-carter")["deaths"]
    assert not death["settled"]
    text = answer()
    for code in set(death["codes"]):
        assert text.count(f"`{code}: ") == death["codes"].count(code)
    assert "no owners on 2026-12-04: the death of mary-a-carter is not settled" in text


def test_no_local_home_path_is_left() -> None:
    text = page()
    for leak in ("/Users/", "-Users-", ".claude/projects", "/tmp/cc-socks/", "/private/tmp/"):
        assert leak not in text, leak
    assert '"messaging_socket_path":"[local socket]"' in text
    assert "the session's messaging socket as `[local socket]`" in text


def test_the_readme_links_the_skill_and_the_session() -> None:
    readme = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    assert "](../skills/every-heir/SKILL.md)" in readme
    assert "](skill-session-real.md)" in readme
    assert "claude --plugin-dir ." in readme
