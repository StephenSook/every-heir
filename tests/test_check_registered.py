"""`model-test --check` judges each record set by the tree at its registration commit: the rules,
the family files and the sealed record the runs were registered under. A rule era verified later
(1982 to 1997) would otherwise turn a family the runs left out into one they "skipped", and the
committed records would fail a check they passed when they were made."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from everyheir import cypher
from everyheir.modeltest import cases, records
from everyheir.rules import REPO_ROOT, load_rules


def clone(tmp_path: Path) -> Path:
    root = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "--quiet", "--local", str(REPO_ROOT), str(root)],
        check=True, capture_output=True, timeout=120,
    )  # fmt: skip
    return root


def unverify_every_era(root: Path) -> None:
    """A live rules change after registration: one quote in every era no longer matches its
    source, so no era verifies and the live case list leaves every family out."""
    path = root / "rules" / "georgia.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for era in data["eras"]:
        if era.get("quotes"):
            era["quotes"][0]["text"] += " planted"
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def test_the_committed_records_pass_at_their_registration() -> None:
    problems, lines = records.check_at_registration(REPO_ROOT)
    assert problems == []
    assert any(line.startswith(f"{records.RECORDS}/2026-12-02-full ") for line in lines)


def test_a_rules_change_after_registration_does_not_move_the_check(tmp_path: Path) -> None:
    root = clone(tmp_path)
    unverify_every_era(root)
    live = load_rules(root)
    old_way, _ = records.check(root, cases.case_list(root, live), live)
    assert old_way, "the planted change should break a check that reads the live rules"
    problems, _ = records.check_at_registration(root)
    assert problems == []


def test_the_tree_is_the_registration_commits(tmp_path: Path) -> None:
    commit = records.registered_commit(REPO_ROOT)
    with records.registered_tree(REPO_ROOT, commit) as tree:
        shown = subprocess.run(
            ["git", "show", f"{commit}:rules/georgia.json"],
            cwd=REPO_ROOT, capture_output=True, check=True, timeout=60,
        ).stdout  # fmt: skip
        assert (tree / "rules" / "georgia.json").read_bytes() == shown
        assert (tree / "families" / "bell-v-carter.json").is_file()


def test_an_unknown_registration_commit_stops_the_check(tmp_path: Path) -> None:
    try:
        with records.registered_tree(REPO_ROOT, "0" * 40):
            raise AssertionError("an unknown commit gave a tree")
    except records.RegistrationTreeError as error:
        assert "0000000000" in str(error)


def test_the_registered_case_list_needs_none_of_todays_cypher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Cypher file removed after registration: building the old case list with this
    checkout's Cypher fails, and building it with the snapshot's own files doesn't."""
    commit = records.registered_commit(REPO_ROOT)
    with records.registered_tree(REPO_ROOT, commit) as tree:
        want = cases.case_list(tree, load_rules(tree))
        empty = tmp_path / "no-cypher"
        empty.mkdir()
        monkeypatch.setattr(cypher, "CYPHER_DIR", empty)
        cypher.statements.cache_clear()
        with pytest.raises(FileNotFoundError):
            cases.case_list(tree, load_rules(tree))
        assert records.registered_case_list(tree) == want


def test_the_snapshots_own_code_builds_the_case_list(tmp_path: Path) -> None:
    commit = records.registered_commit(REPO_ROOT)
    with records.registered_tree(REPO_ROOT, commit) as tree:
        snapshot = tmp_path / "snapshot"
        shutil.copytree(tree, snapshot)
    module = snapshot / "src" / "everyheir" / "modeltest" / "cases.py"
    with module.open("a", encoding="utf-8") as out:
        out.write(
            '\n\ndef case_list(*args, **kwargs):\n    raise RuntimeError("the snapshot ran")\n'
        )
    with pytest.raises(records.RegistrationTreeError, match="the snapshot ran"):
        records.registered_case_list(snapshot)


def test_check_at_registration_uses_the_snapshots_case_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def built_here(tree: Path) -> None:
        raise LookupError(f"registered_case_list({tree.name})")

    monkeypatch.setattr(records, "registered_case_list", built_here)
    with pytest.raises(LookupError, match="registered_case_list"):
        records.check_at_registration(REPO_ROOT)
