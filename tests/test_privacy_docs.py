"""What the docs tell a family about where their facts can go.

Heir hunters look for heirs who don't know they own a share, and a family tree with every
owner and share is what they want. The docs say plainly where an entered family can travel:
to an AI agent's model provider over MCP, and into shell history or a redirected file from
the CLI. The phone network guard's README sentence names exactly the APIs it scans.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def flat(path: str) -> str:
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


def test_the_mcp_docs_warn_that_an_agent_sends_the_family_to_its_provider() -> None:
    readme = flat("README.md").split("### Enter a family with MCP", 1)[1].split(" ### ", 1)[0]
    assert (
        "When an AI agent drives these tools, every name, date and share it enters or reads goes"
        " to that agent's model provider, and the provider may keep the conversation." in readme
    )
    assert "The server keeps every call and its reply in memory until the connection ends" in readme
    agents = flat("AGENTS.md").split("## Enter a family", 1)[1]
    assert "Everything you enter and every reply goes to your model provider" in agents
    assert (
        "tell them so, and say they can enter the family in the web page or a phone app" in agents
    )
    assert "goes to the model provider the same way" in flat("docs/mcp-session-real.md")


def test_the_readme_says_cli_output_and_arguments_can_stay_on_the_machine() -> None:
    section = flat("README.md").split("### Ask the store yourself", 1)[1].split(" ### ", 1)[0]
    assert "`everyheir holdings` prints names and exact shares to the terminal" in section
    assert "the arguments in your shell history" in section


def test_the_network_guard_sentence_names_every_api_the_guard_scans() -> None:
    spec = importlib.util.spec_from_file_location("guards", ROOT / "ios" / "scripts" / "guards.py")
    assert spec and spec.loader
    guards = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guards)
    # Drop the regex escapes (such as a word boundary) so only the API names are left.
    bare = re.sub(r"\\[A-Za-z]", " ", guards.NETWORK.pattern)
    names = {n for n in re.findall(r"[A-Za-z][A-Za-z0-9]*", bare) if len(n) > 1}
    assert {"URLSession", "WebView", "okhttp3", "ktor", "socket"} <= names
    readme = flat("README.md")
    sentence = readme.split("A guard fails if either app's code names a networking API", 1)[1]
    sentence = sentence.split("INTERNET permission.", 1)[0]
    missing = sorted(n for n in names if n not in sentence)
    assert not missing, missing
