"""Run the README's Relate MCP server over stdio."""

from __future__ import annotations

import json
import os
import re
import subprocess
from typing import Any

from everyheir import store
from everyheir.rules import REPO_ROOT

MARKER = "To point your own agent at the store"


def readme_server() -> dict[str, Any]:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    tail = readme[readme.index(MARKER) :]
    match = re.search(r"(?m)^```json\n(.*?)^```$", tail, flags=re.DOTALL)
    assert match is not None
    server: dict[str, Any] = json.loads(match[1])["mcpServers"]["every-heir"]
    return server


class Session:
    def __init__(self, server: dict[str, Any]) -> None:
        assert server["command"] == "relate"
        env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"} | server["env"]
        self.process = subprocess.Popen(
            [store.relate_cli("serve the store over MCP"), *server["args"]],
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
