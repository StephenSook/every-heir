"""GQL's INSERT is a write too. Relate 1.5.0 runs it on a store opened for writing, so each
read-only door has to refuse it the way it refuses CREATE: the Python open, the relate CLI, the
MCP server (scripts/mcp_ask.py) and the page's Ask box (web/src/engine/ask.test.ts). The store's
SHA-256 stays the same."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import relate

from everyheir import store

STORE = store.STORE
INSERTS = [
    "INSERT (:Person {id: 'insert-probe', name: 'Probe'})",
    "MATCH (a:Person {id: 'jc-reed'}), (b:Person {id: 'jj-reed'}) INSERT (a)-[:CHILD_OF]->(b)",
]
COUNT = "MATCH (n) OPTIONAL MATCH (n)-[r]->() RETURN count(DISTINCT n) AS n, count(r) AS r"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("statement", INSERTS)
def test_insert_writes_on_a_store_opened_for_writing(statement: str, tmp_path: Path) -> None:
    """The control: on a copy opened for writing, each INSERT changes the graph, so the refusals
    below come from the read-only open and not from a parse error."""
    copy = tmp_path / "copy.rl"
    shutil.copy(STORE, copy)
    db = relate.Database(str(copy))
    try:
        before = db.execute(COUNT).data
        db.execute(statement)
        assert db.execute(COUNT).data != before
    finally:
        db.close()


@pytest.mark.parametrize("statement", INSERTS)
def test_a_read_only_open_refuses_insert_and_keeps_the_store(statement: str) -> None:
    before = sha256(STORE)
    db = relate.Database(str(STORE), read_only=True)
    try:
        with pytest.raises(relate.RelateNativeError, match="WriteOnReadOnlyAccessDatabase"):
            db.execute(statement)
    finally:
        db.close()
    assert sha256(STORE) == before


@pytest.mark.parametrize("statement", INSERTS)
def test_the_relate_cli_read_only_refuses_insert_and_keeps_the_store(statement: str) -> None:
    before = sha256(STORE)
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"} | {"DO_NOT_TRACK": "1"}
    run = subprocess.run(
        [store.relate_cli("try a write"), "--database", str(STORE), "--read-only", statement],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )
    assert run.returncode == 6 and "WriteOnReadOnlyAccessDatabase" in run.stderr, run.stderr
    assert sha256(STORE) == before
