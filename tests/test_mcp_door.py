"""The README's MCP client config, run as written: relate serve over stdio on the committed
store answers the handshake, offers exactly read_cypher and get_schema, returns J. C. Reed's
5/8 from cypher/holdings.cypher, refuses writes, and leaves the store's bytes as they were."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from typing import Any

from everyheir import store
from everyheir.cypher import query
from everyheir.rules import REPO_ROOT

MARKER = "To point your own agent at the store"


def readme_server() -> dict[str, Any]:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    tail = readme[readme.index(MARKER) :]
    match = re.search(r"(?m)^```json\n(.*?)^```$", tail, flags=re.DOTALL)
    assert match is not None
    server: dict[str, Any] = json.loads(match[1])["mcpServers"]["every-heir"]
    return server


def cli_rows() -> list[dict[str, Any]]:
    """The README's relate CLI line's rows, for the same tract and date."""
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
            'as_of="1920-12-31"',
            query("holdings"),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env={k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"} | {"DO_NOT_TRACK": "1"},
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    return [json.loads(line) for line in run.stdout.splitlines() if line.strip()]


class Session:
    def __init__(self, server: dict[str, Any]) -> None:
        assert server["command"] == "relate"
        env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"} | server["env"]
        self.process = subprocess.Popen(
            [store.relate_cli(), *server["args"]],
            cwd=REPO_ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        self.next_id = 0

    def send(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        assert self.process.stdin is not None and self.process.stdout is not None
        self.next_id += 1
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": self.next_id, "method": method}
        if params is not None:
            message["params"] = params
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        reply: dict[str, Any] = json.loads(self.process.stdout.readline())
        assert reply["id"] == self.next_id, reply
        return reply

    def notify(self, method: str) -> None:
        assert self.process.stdin is not None
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
        self.process.stdin.flush()

    def read(self, statement: str, parameters: dict[str, Any] | None = None) -> dict[str, Any]:
        arguments: dict[str, Any] = {"statement": statement}
        if parameters is not None:
            arguments["parameters"] = parameters
        result: dict[str, Any] = self.send(
            "tools/call", {"name": "read_cypher", "arguments": arguments}
        )["result"]
        return result

    def close(self) -> str:
        assert self.process.stdin is not None and self.process.stderr is not None
        self.process.stdin.close()
        self.process.wait(timeout=30)
        return self.process.stderr.read()


def test_the_readme_config_serves_the_store_read_only() -> None:
    server = readme_server()
    assert server["args"] == [
        "serve",
        "--mcp",
        "stdio",
        "--read-only",
        "--database",
        "data/every-heir.rl",
    ]
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    files = sorted(p.name for p in store.STORE.parent.iterdir())
    session = Session(server)
    try:
        hello = session.send(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "every-heir-tests", "version": "0"},
            },
        )["result"]
        assert hello["serverInfo"] == {"name": "relate-mcp", "version": "1.5.0"}
        session.notify("notifications/initialized")

        tools = session.send("tools/list")["result"]["tools"]
        assert sorted(t["name"] for t in tools) == ["get_schema", "read_cypher"]
        assert all(t["annotations"]["readOnlyHint"] for t in tools)

        held = session.read(query("holdings"), {"tract": "reed-premises", "as_of": "1920-12-31"})
        assert not held.get("isError"), held
        body = json.loads(held["content"][0]["text"])
        assert body["error"] is None
        owners = {r["owner"]: (r["num"], r["den"], r["paths"]) for r in body["rows"]}
        assert owners["jc-reed"] == ("5", "8", 2)
        assert len(owners) == 8
        assert body["rows"] == cli_rows()

        for write in (
            "CREATE (:Person {id: 'mcp-write-probe'}) RETURN 1 AS one",
            "MATCH (t:Tract {id: 'reed-premises'}) SET t.probe = 1 RETURN t.id AS id",
            "MATCH (p:Person {id: 'jc-reed'}) DETACH DELETE p",
        ):
            refused = session.read(write)
            assert refused.get("isError") is True, (write, refused)
        after = json.loads(
            session.read("MATCH (t:Tract) RETURN t.probe AS probe, count(*) AS n")["content"][0][
                "text"
            ]
        )
        assert after["rows"] == [{"probe": None, "n": 1}]
        people = json.loads(
            session.read("MATCH (p:Person {id: 'jc-reed'}) RETURN count(p) AS n")["content"][0][
                "text"
            ]
        )
        assert people["rows"] == [{"n": 1}]
    finally:
        log = session.close()
    assert "opened the store read-only" in log
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in store.STORE.parent.iterdir()) == files
