"""`model-test --check` needs the full git history: in a shallow clone the registration commit
it finds can be the graft root, and the commits that changed a record set can be cut off. So a
shallow clone is a problem, with how to fix it, and the check stops there."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from everyheir.modeltest import cases, records
from everyheir.rules import REPO_ROOT, load_rules

SHALLOW = "--check needs the full git history, and this clone is shallow: run git fetch --unshallow"


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=root, capture_output=True, text=True, check=True,
    )  # fmt: skip


def test_a_shallow_clone_is_a_problem_and_a_full_one_is_not(tmp_path: Path) -> None:
    root = tmp_path / "full"
    root.mkdir()
    git(root, "init", "-q")
    for n in (1, 2):
        (root / "a.txt").write_text(f"{n}\n", encoding="utf-8")
        git(root, "add", ".")
        git(root, "commit", "-q", "-m", f"commit {n}")
    git(tmp_path, "clone", "-q", "--depth", "1", f"file://{root}", "shallow")
    assert records.history_problems(root) == []
    assert records.history_problems(tmp_path / "shallow") == [SHALLOW]


def test_this_checkout_has_its_full_history() -> None:
    assert records.history_problems(REPO_ROOT) == []


def test_check_stops_at_a_shallow_clone(monkeypatch: pytest.MonkeyPatch) -> None:
    book = load_rules(REPO_ROOT)
    listed = cases.case_list(REPO_ROOT, book)
    monkeypatch.setattr(records, "history_problems", lambda root: [SHALLOW])
    assert records.check(REPO_ROOT, listed, book) == ([SHALLOW], [])


def test_the_registration_tree_is_never_read_from_a_shallow_clone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_tree(root: Path, commit: str) -> None:
        raise AssertionError(f"read the tree of {commit}")

    monkeypatch.setattr(records, "history_problems", lambda root: [SHALLOW])
    monkeypatch.setattr(records, "registered_tree", no_tree)
    assert records.check_at_registration(REPO_ROOT) == ([SHALLOW], [])
