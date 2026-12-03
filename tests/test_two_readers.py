"""Run both README readers at the same time on the committed store."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from typing import Any

from everyheir import store
from everyheir.cypher import query
from everyheir.rules import REPO_ROOT
from test_mcp_door import Session, readme_server
from test_readme import fence_after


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
