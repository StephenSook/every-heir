"""Check the README's MCP door with no agent and no model.

    uv run python scripts/mcp_ask.py

Exit 0 when every check passes. Exit 1 with a one-line reason when a check fails.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from everyheir import store
from everyheir.cypher import query

CLIENT = Path(__file__).with_name("mcp_client.py")
ASK = {"tract": "reed-premises", "as_of": "1920-12-31"}
PROTOCOL = "2025-06-18"
WRITE = "CREATE (:Person {id: 'mcp-ask-probe'}) RETURN 1 AS one"


class Failed(Exception):
    """A check failed. The message gives the reason."""


def check() -> list[str]:
    os.environ.pop("RELATE_PREVIEW", None)
    if not store.STORE.is_file():
        raise Failed(store.missing(store.STORE))
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()

    spec = importlib.util.spec_from_file_location("mcp_client", CLIENT)
    if spec is None or spec.loader is None:
        raise Failed(f"can't load {CLIENT.name}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    server: dict[str, Any] = module.readme_server()
    if server["command"] != "relate" or server["args"] != [
        "serve",
        "--mcp",
        "stdio",
        "--read-only",
        "--database",
        "data/every-heir.rl",
    ]:
        raise Failed("the README must serve data/every-heir.rl read-only over MCP stdio")

    session: Any = module.Session(server)
    try:
        hello: dict[str, Any] = session.send(
            "initialize",
            {
                "protocolVersion": PROTOCOL,
                "capabilities": {},
                "clientInfo": {"name": "every-heir-ask", "version": "0"},
            },
        )
        if hello["result"]["protocolVersion"] != PROTOCOL:
            raise Failed(f"the server did not initialize MCP {PROTOCOL}")
        session.notify("notifications/initialized")

        tools: list[dict[str, Any]] = session.send("tools/list")["result"]["tools"]
        names = sorted(tool["name"] for tool in tools)
        if names != ["get_schema", "read_cypher"]:
            raise Failed(f"unexpected tools {names!r}")
        if any(tool.get("annotations", {}).get("readOnlyHint") is not True for tool in tools):
            raise Failed("both tools must have readOnlyHint set to true")

        held: dict[str, Any] = session.read(query("holdings"), ASK)
        if held.get("isError"):
            raise Failed(f"the holdings query failed with {held!r}")
        body = json.loads(held["content"][0]["text"])
        if body["error"] is not None:
            raise Failed(f"the holdings query failed with {body['error']!r}")
        row = next((row for row in body["rows"] if row["owner"] == "jc-reed"), None)
        if row is None or (row.get("num"), row.get("den"), row.get("paths")) != ("5", "8", 2):
            raise Failed(f"J. C. Reed's row must show 5/8 through 2 paths. Got {row!r}")

        refused: dict[str, Any] = session.read(WRITE)
        if refused.get("isError") is not True:
            raise Failed("read_cypher did not refuse the write")
        refusal = refused["content"][0]["text"].partition("\n")[0].strip()[:200].rstrip()
        if not refusal:
            raise Failed("the write refusal has no text on its first line")
    finally:
        try:
            log: str = session.close()
        except subprocess.TimeoutExpired:
            session.process.kill()
            session.process.wait()
            raise

    if "opened the store read-only" not in log:
        raise Failed("the server log does not say it opened the store read-only")
    if hashlib.sha256(store.STORE.read_bytes()).hexdigest() != before:
        raise Failed("the store's SHA-256 changed")

    return [
        "Recorded SHA-256 of data/every-heir.rl.",
        "Started the README's MCP server.",
        f"Initialized MCP {PROTOCOL}.",
        f"Tools: {', '.join(names)}",
        json.dumps(row),
        f"Write refused: {refusal}",
        "Server opened the store read-only.",
        "SHA-256 unchanged.",
    ]


def main() -> int:
    try:
        lines = check()
    except (
        Failed,
        AssertionError,
        AttributeError,
        LookupError,
        OSError,
        TypeError,
        ValueError,
        store.StoreError,
        subprocess.SubprocessError,
    ) as error:
        reason = str(error).strip() or type(error).__name__
        print(f"mcp_ask: {reason.splitlines()[0]}")
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
