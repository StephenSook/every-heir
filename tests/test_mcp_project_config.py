"""The repo's .mcp.json: Claude Code opened in a clone offers Relate's own read-only MCP server on
the committed store and the family-entry server, both started from the repo root with relative
paths and no secrets. Each server the file names starts and lists its tools."""

from __future__ import annotations

import json
import os
import subprocess
from typing import Any

import pytest

from everyheir import mcp_server
from everyheir.rules import REPO_ROOT

CONFIG = REPO_ROOT / ".mcp.json"
RELATE_ARGS = ["serve", "--mcp", "stdio", "--read-only", "--database", "data/every-heir.rl"]


def servers() -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = json.loads(CONFIG.read_text(encoding="utf-8"))["mcpServers"]
    return found


def test_the_project_config_names_relates_read_only_server_and_the_entry_server() -> None:
    found = servers()
    assert found == {
        "every-heir": {"command": "relate", "args": RELATE_ARGS, "env": {"DO_NOT_TRACK": "1"}},
        "every-heir-entry": {
            "command": "uv",
            "args": ["run", "everyheir", "mcp"],
            "env": {"DO_NOT_TRACK": "1"},
        },
    }
    # The Relate server is the one the README shows, so the two can't drift apart.
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    shown = readme.split("To point your own agent at the store", 1)[1].split("```json\n", 1)[1]
    assert json.loads(shown.split("```", 1)[0])["mcpServers"]["every-heir"] == found["every-heir"]
    try_it = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    flat = " ".join(try_it.split())
    assert (
        "Open this repo in Claude Code and it finds both servers in [.mcp.json](../.mcp.json), with"
        " paths relative to the repo root." in flat
    )
    text = CONFIG.read_text(encoding="utf-8").lower()
    for word in ("/users/", "/home/", "~", "key", "token", "secret", "password"):
        assert word not in text, word


def tools(server: dict[str, Any]) -> list[str]:
    """Start one server the way an MCP client does, from the repo root, and list its tools."""
    messages = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "every-heir-config-test", "version": "0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"} | server["env"]
    done = subprocess.run(
        [server["command"], *server["args"]],
        cwd=REPO_ROOT,
        input="".join(json.dumps(message) + "\n" for message in messages),
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    replies = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    (listed,) = [reply for reply in replies if reply.get("id") == 2]
    return sorted(tool["name"] for tool in listed["result"]["tools"])


@pytest.mark.parametrize("name", ["every-heir", "every-heir-entry"])
def test_each_server_in_the_project_config_starts_and_lists_its_tools(name: str) -> None:
    expected = {
        "every-heir": ["get_schema", "read_cypher"],
        "every-heir-entry": sorted(mcp_server.SCHEMAS),
    }
    assert tools(servers()[name]) == expected[name]
