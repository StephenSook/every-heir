"""A command the README prints names a missing committed store and the step that brings it back,
instead of a traceback or a bare file error."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from everyheir import store
from everyheir.explain import explain
from everyheir.rules import REPO_ROOT, load_rules

EXPORT = REPO_ROOT / "data" / "export" / "reed-v-norman.json"
MESSAGE = "data/every-heir.rl is missing: restore it with `git checkout -- data/every-heir.rl`"


def load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_the_message_names_the_file_and_the_step(tmp_path: Path) -> None:
    assert store.missing(REPO_ROOT / "data" / "every-heir.rl") == MESSAGE
    assert store.missing(tmp_path / "data" / "every-heir.rl", tmp_path) == MESSAGE


def test_explain_names_a_missing_store(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "cypher").mkdir()
    shutil.copy(REPO_ROOT / "cypher" / "holdings.cypher", tmp_path / "cypher")
    assert explain("reed-premises", date(1920, 12, 31), tmp_path) == 1
    assert capsys.readouterr().err.strip() == MESSAGE


def test_store_opens_names_a_missing_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    opens = load("store_opens")
    monkeypatch.setattr(store, "STORE", tmp_path / "every-heir.rl")
    assert opens.main([str(tmp_path / "every-heir.rl")]) == 1
    assert "is missing" in capsys.readouterr().out
    assert opens.main([str(tmp_path / "other.rl")]) == 1
    assert (
        "does not exist: give the path of a .rl store, such as data/every-heir.rl"
        in capsys.readouterr().out
    )


def test_rollback_check_names_a_missing_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    check = load("rollback_check")
    monkeypatch.setattr(check, "REPO", tmp_path)
    assert check.main() == 1
    assert capsys.readouterr().out.strip() == MESSAGE


def test_verify_names_a_missing_store(tmp_path: Path) -> None:
    facts = load("make_facts")
    with pytest.raises(facts.FactsError) as raised:
        facts._store(tmp_path, None)
    assert str(raised.value) == MESSAGE


def test_build_store_check_names_a_missing_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(store.StoreError) as raised:
        store.render_manifest(tmp_path)
    assert str(raised.value) == MESSAGE
    build = load("build_store")
    manifest = tmp_path / "MANIFEST.sha256"
    manifest.write_text("x\n", encoding="utf-8")
    monkeypatch.setattr(store, "MANIFEST", manifest)
    monkeypatch.setattr(build, "REPO_ROOT", tmp_path)
    assert build.check_manifest() == [MESSAGE]


def test_mcp_ask_names_a_missing_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ask = load("mcp_ask")
    monkeypatch.setattr(store, "STORE", tmp_path / "every-heir.rl")
    assert ask.main() == 1
    assert "is missing" in capsys.readouterr().out


def test_mcp_ask_names_a_missing_relate_cli_and_the_fix(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ask = load("mcp_ask")
    monkeypatch.setattr("everyheir.store.shutil.which", lambda _name: None)
    assert ask.main() == 1
    out = capsys.readouterr().out
    assert "the relate CLI 1.5.0 is needed to serve the store over MCP" in out
    assert "bash scripts/install-relate.sh" in out
    assert "to write the .rl" not in out


def test_a_missing_file_that_isnt_committed_gets_no_restore_step(tmp_path: Path) -> None:
    """Only a committed file is restored with git checkout. Any other path is named alone, so the
    message never points at the committed store when a different file is missing."""
    copy = REPO_ROOT / "data" / "review-missing-copy.rl"
    assert store.missing(copy) == "data/review-missing-copy.rl is missing"
    assert store.missing(tmp_path / "missing.rl") == f"{tmp_path / 'missing.rl'} is missing"
    assert store.problems(tmp_path / "missing.rl", {}) == [f"{tmp_path / 'missing.rl'} is missing"]


def test_mcp_session_names_a_missing_store_and_a_missing_relate_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = load("mcp_session")
    monkeypatch.setattr(session, "REPO", tmp_path)
    assert session.main(["--check"]) == 2
    err = capsys.readouterr().err
    assert MESSAGE in err and "Errno" not in err
    monkeypatch.undo()
    monkeypatch.setattr("everyheir.store.shutil.which", lambda _name: None)
    assert session.main(["--check"]) == 2
    err = capsys.readouterr().err
    assert "the relate CLI 1.5.0 is needed to serve the store over MCP" in err


def test_a_rebuild_without_the_relate_cli_names_it_with_no_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    build = load("build_store")
    monkeypatch.setattr(sys, "argv", ["build_store.py"])
    monkeypatch.setattr(build, "build_exports", lambda _dir: [])
    monkeypatch.setattr(build, "bundled_export", lambda _fresh: {})
    monkeypatch.setattr(build, "bundled", lambda: {})

    def no_cli(*_args: object) -> None:
        raise store.StoreError(
            "the relate CLI 1.5.0 is needed to write the .rl (relate clone):"
            " run bash scripts/install-relate.sh"
        )

    monkeypatch.setattr(store, "stage_if_stale", no_cli)
    assert build.main() == 1
    out = capsys.readouterr().out
    assert "build_store: the relate CLI 1.5.0 is needed" in out


def test_store_checks_name_the_store_they_were_given(tmp_path: Path) -> None:
    """A stale or missing store is reported under its own path, never the committed store's."""
    other = REPO_ROOT / "data" / "rules-only.rl"
    found = store.problems(other, json.loads(EXPORT.read_text(encoding="utf-8")))
    assert found and all(line.startswith("data/rules-only.rl ") for line in found), found
    assert store.rules_only_problems(tmp_path / "gone.rl", load_rules()) == [
        f"{tmp_path / 'gone.rl'} is missing"
    ]
    assert store.rules_only_problems(store.RULES_ONLY.with_name("gone.rl"), load_rules()) == [
        "data/gone.rl is missing"
    ]
