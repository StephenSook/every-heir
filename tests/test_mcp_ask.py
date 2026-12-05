"""Check the README's MCP example against the committed store."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys

import pytest

from everyheir.rules import REPO_ROOT
from test_readme import fence_after

SCRIPT = REPO_ROOT / "scripts" / "mcp_ask.py"


def test_the_mcp_check_matches_the_readme() -> None:
    run = subprocess.run(
        [sys.executable, "-I", str(SCRIPT)],
        cwd=REPO_ROOT,
        env={k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    lines = run.stdout.splitlines()
    assert "Tools: get_schema, read_cypher" in lines
    row = json.loads(next(line for line in lines if line.startswith("{")))
    assert (row["owner"], row["num"], row["den"], row["paths"]) == ("jc-reed", "5", "8", 2)
    refusal = next(line for line in lines if line.startswith("Write refused: "))
    assert 0 < len(refusal.removeprefix("Write refused: ")) <= 200
    assert lines[-1] == "SHA-256 unchanged."

    readme = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    section = readme.split("An unknown tract id prints nothing", 1)[1].split("\n### ", 1)[0]
    example = section.split("uv run python scripts/mcp_ask.py\n```", 1)[1]
    assert run.stdout == fence_after(example, "It prints:")


def test_an_earlier_holdings_date_fails_the_row_check(monkeypatch: pytest.MonkeyPatch) -> None:
    spec = importlib.util.spec_from_file_location("mcp_ask", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)

    monkeypatch.setitem(module.ASK, "as_of", "1890-01-01")
    monkeypatch.setenv("RELATE_PREVIEW", "not-a-feature")
    with pytest.raises(module.Failed, match=r"J\. C\. Reed's row"):
        module.check()


def test_the_expected_row_comes_from_the_export_not_a_literal() -> None:
    """J. C. Reed's row is checked against the committed export, not a typed literal."""
    spec = importlib.util.spec_from_file_location("mcp_ask_row", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["mcp_ask_row"] = module
    spec.loader.exec_module(module)
    assert module.expected_row("jc-reed") == {"num": "5", "den": "8", "paths": 2}
    assert '("5", "8", 2)' not in SCRIPT.read_text(encoding="utf-8")


def test_the_expected_row_does_not_read_the_store(monkeypatch: pytest.MonkeyPatch) -> None:
    """The expected row comes from the committed export, which build_store --check ties to the
    store, so a changed query can't change both sides of the comparison at once."""
    spec = importlib.util.spec_from_file_location("mcp_ask_export", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)

    def no_store(*_args: object) -> None:
        pytest.fail("expected_row opened the store")

    monkeypatch.setattr("everyheir.engine.Graph.open", no_store)
    assert module.expected_row("jc-reed") == {"num": "5", "den": "8", "paths": 2}
    monkeypatch.setitem(module.ASK, "as_of", "1890-01-01")
    assert module.expected_row("jc-reed") is None


def test_a_mismatch_names_the_export_as_the_expected_side() -> None:
    assert "must match the committed export" in SCRIPT.read_text(encoding="utf-8")
    assert "the engine's read" not in SCRIPT.read_text(encoding="utf-8")


def test_the_mcp_check_tries_gql_insert_too() -> None:
    """The run above passes only if read_cypher refuses each of these as well."""
    spec = importlib.util.spec_from_file_location("mcp_ask_inserts", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert len(module.INSERTS) == 2 and all(" INSERT " in f" {q} " for q in module.INSERTS)


def test_only_the_servers_refusal_counts_as_one() -> None:
    """Another error, even one whose text holds the word read-only, is not a refusal."""
    spec = importlib.util.spec_from_file_location("mcp_ask_refusal", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.READ_ONLY.search("Only MATCH queries are allowed for read-query")
    assert not module.READ_ONLY.search("Error: syntax error: cannot parse date 'read-only'")
    assert not module.READ_ONLY.search("Query timed out")
