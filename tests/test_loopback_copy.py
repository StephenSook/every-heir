"""scripts/loopback_copy.py: copy the graph with relate pull and relate push over loopback HTTP,
with no Neo4j server. A copy of the committed store is served read-only on 127.0.0.1, pull takes
its passed-to subgraph into a new store, a dry run of push sends nothing, and push copies that
store into a second, writable local server. The committed store is never served or opened for
writing."""

from __future__ import annotations

import hashlib
import importlib.util
import shutil
from pathlib import Path
from typing import Any

import pytest

from everyheir.rules import REPO_ROOT
from test_readme import fence_after

SCRIPT = REPO_ROOT / "scripts" / "loopback_copy.py"
STORE = REPO_ROOT / "data" / "every-heir.rl"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("loopback_copy", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def relate_cli() -> None:
    if shutil.which("relate") is None:
        pytest.skip("The relate CLI is not on PATH. CI installs it.")


def test_a_free_loopback_port_is_on_127_0_0_1() -> None:
    port = load().free_port()
    assert 1024 < port < 65536


@pytest.mark.usefixtures("relate_cli")
def test_the_round_trip_pulls_dry_runs_and_pushes(capsys: pytest.CaptureFixture[str]) -> None:
    before = hashlib.sha256(STORE.read_bytes()).hexdigest()
    assert load().main([]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "pulled 10 nodes and 10 PASSED_TO relationships from the read-only copy" in lines
    assert "dry run: nothing sent, the target still holds 0 nodes" in lines
    assert "pushed 10 nodes and 10 PASSED_TO relationships into the target" in lines
    assert "J. C. Reed got 1/2 from J. J. Reed in the target, as in the store" in lines
    assert lines[-1] == "loopback copy: PASS"
    assert hashlib.sha256(STORE.read_bytes()).hexdigest() == before
    readme = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    section = readme.split("### Copy the graph with pull and push, over loopback", 1)[1]
    assert fence_after(section, "It prints:").splitlines() == lines
    assert (
        fence_after(section, "the round trip runs").strip()
        == "uv run python scripts/loopback_copy.py"
    )


@pytest.mark.usefixtures("relate_cli")
def test_push_from_the_committed_store_hits_relate_1_5_0s_constraint_gap(tmp_path: Path) -> None:
    """Relate 1.5.0's push reads the source's SHOW CONSTRAINTS and needs a properties list on
    every row. The ontology's relationship endpoint constraints have none, so a push from the
    store itself stops. The pulled copy holds no such constraint, so the script pushes that. When
    a Relate release fixes this, this test fails and the README's note comes out."""
    copy = tmp_path / "copy.rl"
    shutil.copy(STORE, copy)
    loop = load()
    with loop.served(tmp_path / "target.rl", read_only=False) as url:
        done = loop.push(url, copy, dry_run=True)
    assert done.returncode != 0
    assert 'a SHOW CONSTRAINTS row is missing list column "properties"' in done.stdout + done.stderr
