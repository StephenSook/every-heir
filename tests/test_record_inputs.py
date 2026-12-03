"""`model-test --check` binds each record set to the code and data its runs read. Git names the
commit that added the set's runs.json, and every run input there (the package, the Cypher, the
rules, the family files and the lockfiles) must match the registration commit. A run input that
changed in between is a problem."""

from __future__ import annotations

import subprocess
from pathlib import Path

from everyheir.modeltest import records
from everyheir.rules import REPO_ROOT


def git(root: Path, *args: str) -> str:
    run = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=root, capture_output=True, text=True, check=True,
    )  # fmt: skip
    return run.stdout.strip()


def repo(tmp_path: Path) -> tuple[Path, str]:
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "register")
    return root, git(root, "rev-parse", "HEAD")


def record(root: Path) -> None:
    folder = root / records.RECORDS / "x"
    folder.mkdir(parents=True)
    (folder / "runs.json").write_text("[]\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "record")


def test_the_committed_record_sets_ran_on_the_registered_inputs() -> None:
    commit = records.registered_commit(REPO_ROOT)
    assert commit
    assert records.input_problems(REPO_ROOT, commit) == []


def test_a_record_set_added_after_an_input_changed_is_a_problem(tmp_path: Path) -> None:
    root, registered = repo(tmp_path)
    (root / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
    git(root, "commit", "-q", "-am", "change the code")
    record(root)
    assert records.input_problems(root, registered) == [
        f"{records.RECORDS}/x: its run inputs changed between the registration commit and the"
        " commit that recorded it (src)"
    ]


def test_an_unchanged_input_passes(tmp_path: Path) -> None:
    root, registered = repo(tmp_path)
    (root / "notes.md").write_text("not a run input\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "a note")
    record(root)
    assert records.input_problems(root, registered) == []


def test_an_unknown_registration_commit_is_a_problem_not_a_pass(tmp_path: Path) -> None:
    root, _ = repo(tmp_path)
    record(root)
    found = records.input_problems(root, "0" * 40)
    assert len(found) == 1 and "could not compare its run inputs" in found[0]


def test_an_uncommitted_record_set_is_a_problem(tmp_path: Path) -> None:
    root, registered = repo(tmp_path)
    folder = root / records.RECORDS / "x"
    folder.mkdir(parents=True)
    (folder / "runs.json").write_text("[]\n", encoding="utf-8")
    assert records.input_problems(root, registered) == [
        f"{records.RECORDS}/x: no commit records it yet, so its run inputs can't be compared"
    ]
