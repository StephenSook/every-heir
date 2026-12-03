"""Run both README readers at the same time on the committed store: the MCP server holds the
file open while the relate CLI line reads it."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from everyheir import store
from everyheir.cypher import query
from everyheir.rules import REPO_ROOT
from test_mcp_door import Session, readme_server
from test_readme import fence_after


def holds_open(pid: int) -> bool:
    """Whether the process has data/every-heir.rl open: /proc on Linux, lsof elsewhere."""
    target = str(store.STORE.resolve())
    fds = Path(f"/proc/{pid}/fd")
    if fds.is_dir():
        return any(os.path.realpath(fd) == target for fd in fds.iterdir())
    listed = subprocess.run(
        ["lsof", "-p", str(pid), "-Fn"], capture_output=True, text=True, timeout=30
    )
    assert listed.returncode == 0, listed.stderr
    return any(
        os.path.realpath(line[1:]) == target
        for line in listed.stdout.splitlines()
        if line[:1] == "n"
    )


def holdings_rows(
    session: Session, statement: str, parameters: dict[str, Any]
) -> list[dict[str, Any]]:
    result = session.read(statement, parameters)
    assert not result.get("isError"), result
    body = json.loads(result["content"][0]["text"])
    assert body["error"] is None, body
    rows: list[dict[str, Any]] = body["rows"]
    return rows


def test_the_readme_cli_reads_while_mcp_has_the_store_open() -> None:
    server = readme_server()
    assert server["args"] == [
        "serve",
        "--mcp",
        "stdio",
        "--read-only",
        "--database",
        "data/every-heir.rl",
    ]
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    command = fence_after(readme, "### Ask the store yourself").splitlines()[2]
    expected_row = fence_after(readme, "J. C. Reed's row:").strip()
    statement = query("holdings")
    parameters: dict[str, Any] = {"tract": "reed-premises", "as_of": "1920-12-31"}
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"}
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    files = sorted(p.name for p in store.STORE.parent.iterdir())

    idle = subprocess.Popen(["sleep", "30"])
    try:
        assert not holds_open(idle.pid), "holds_open must be false for a process without the file"
    finally:
        idle.kill()
        idle.wait()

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
        first_rows = holdings_rows(session, statement, parameters)

        assert session.process.poll() is None
        assert holds_open(session.process.pid), "the server must hold the store open"
        run = subprocess.run(
            ["bash", "-euo", "pipefail", "-c", command],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        assert run.returncode == 0, f"{run.stdout}\n{run.stderr}"
        assert expected_row in run.stdout.splitlines()

        assert session.process.poll() is None
        second_rows = holdings_rows(session, statement, parameters)
        assert second_rows == first_rows
        owners = {row["owner"]: (row["num"], row["den"], row["paths"]) for row in second_rows}
        assert owners["jc-reed"] == ("5", "8", 2)
    finally:
        log = session.close()

    assert "opened the store read-only" in log, log
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in store.STORE.parent.iterdir()) == files
