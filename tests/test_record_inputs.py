"""`model-test --check` binds each record set to the code and data its runs read. Every commit
that changed a file in the set's folder must have the registration commit's run inputs (the
package, the Cypher, the rules, the family files and the lockfiles). A commit that adds, rewrites
or re-adds a record from other inputs is a problem."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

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


def write_record(folder: Path) -> None:
    folder.mkdir(parents=True)
    (folder / "runs.json").write_text("[]\n", encoding="utf-8")
    (folder / "summary.json").write_text("{}\n", encoding="utf-8")


def record(root: Path, name: str = "x") -> None:
    write_record(root / records.RECORDS / name)
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "record")


def test_the_committed_record_sets_ran_on_the_registered_inputs() -> None:
    commit = records.registered_commit(REPO_ROOT)
    assert commit
    assert records.input_problems(REPO_ROOT, commit) == []


def changed_at(root: Path, what: str = "src") -> str:
    sha = git(root, "rev-parse", "HEAD")
    return (
        f"{records.RECORDS}/x: its run inputs at {sha[:12]}, a commit that changed its files,"
        f" differ from the registration commit's ({what})"
    )


def change_the_code(root: Path, value: str = "2") -> None:
    (root / "src" / "a.py").write_text(f"x = {value}\n", encoding="utf-8")
    git(root, "commit", "-q", "-am", "change the code")


def test_a_record_set_added_after_an_input_changed_is_a_problem(tmp_path: Path) -> None:
    root, registered = repo(tmp_path)
    change_the_code(root)
    record(root)
    assert records.input_problems(root, registered) == [changed_at(root)]


def test_a_rewrite_after_the_add_from_changed_inputs_is_a_problem(tmp_path: Path) -> None:
    root, registered = repo(tmp_path)
    record(root)
    change_the_code(root)
    (root / records.RECORDS / "x" / "runs.json").write_text("[1]\n", encoding="utf-8")
    git(root, "commit", "-q", "-am", "rewrite the record")
    assert records.input_problems(root, registered) == [changed_at(root)]


def test_a_summary_rewrite_from_changed_inputs_is_a_problem(tmp_path: Path) -> None:
    root, registered = repo(tmp_path)
    record(root)
    change_the_code(root)
    (root / records.RECORDS / "x" / "summary.json").write_text('{"x": 1}\n', encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "rewrite the summary")
    assert records.input_problems(root, registered) == [changed_at(root)]


def test_a_delete_and_re_add_from_changed_inputs_is_a_problem(tmp_path: Path) -> None:
    root, registered = repo(tmp_path)
    record(root)
    git(root, "rm", "-q", "-r", records.RECORDS)
    git(root, "commit", "-q", "-m", "delete the record")
    change_the_code(root)
    record(root)
    assert records.input_problems(root, registered) == [changed_at(root)]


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


def test_an_uncommitted_edit_of_a_committed_record_is_a_problem(tmp_path: Path) -> None:
    root, registered = repo(tmp_path)
    record(root)
    assert records.input_problems(root, registered) == []
    (root / records.RECORDS / "x" / "runs.json").write_text("[1]\n", encoding="utf-8")
    edited = [
        f"{records.RECORDS}/x: its files differ from the last commit (runs.json), so what"
        " --check reads isn't what git recorded"
    ]
    assert records.input_problems(root, registered) == edited
    git(root, "checkout", "-q", "--", ".")
    (root / records.RECORDS / "x" / "extra.json").write_text("{}\n", encoding="utf-8")
    assert records.input_problems(root, registered) == [
        edited[0].replace("(runs.json)", "(extra.json)")
    ]


def test_a_failed_git_read_of_the_working_tree_is_a_problem_not_a_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, registered = repo(tmp_path)
    record(root)
    real = records._git_paths

    def failing_ls_files(where: Path, *args: str) -> list[str] | None:
        return None if args[:2] == ("ls-files", "--others") else real(where, *args)

    monkeypatch.setattr(records, "_git_paths", failing_ls_files)
    assert records.input_problems(root, registered) == [
        f"{records.RECORDS}/x: could not compare its files with the last commit"
    ]


@pytest.mark.parametrize("moved", ["folder", "file"])
def test_a_record_made_under_another_path_is_followed_through_the_rename(
    tmp_path: Path, moved: str
) -> None:
    """Recorded from changed code under another path, then the code reverted and the record
    moved in: the commit that recorded it is still checked."""
    root, registered = repo(tmp_path)
    change_the_code(root)
    write_record(root / records.RECORDS / "old")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "record under another name")
    recorded = git(root, "rev-parse", "HEAD")
    change_the_code(root, "1")
    if moved == "folder":
        git(root, "mv", f"{records.RECORDS}/old", f"{records.RECORDS}/x")
    else:
        (root / records.RECORDS / "x").mkdir()
        for file in ("runs.json", "summary.json"):
            git(root, "mv", f"{records.RECORDS}/old/{file}", f"{records.RECORDS}/x/{file}")
    git(root, "commit", "-q", "-m", "move the record")
    assert records.input_problems(root, registered) == [
        f"{records.RECORDS}/x: its run inputs at {recorded[:12]}, a commit that changed its"
        " files, differ from the registration commit's (src)"
    ]


def test_a_failed_git_read_of_the_history_is_a_problem_not_a_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, registered = repo(tmp_path)
    record(root)
    real = records._git

    def failing_follow(where: Path, *args: str) -> tuple[int, str]:
        return (128, "") if "--follow" in args else real(where, *args)

    monkeypatch.setattr(records, "_git", failing_follow)
    assert records.input_problems(root, registered) == [
        f"{records.RECORDS}/x: could not read the commits that changed it from git"
    ]


def test_a_record_set_whose_runs_file_was_deleted_is_still_checked(tmp_path: Path) -> None:
    """Deleting runs.json and leaving summary.json must not make the folder vanish from the
    check: git still names the folder."""
    root, registered = repo(tmp_path)
    record(root)
    (root / records.RECORDS / "x" / "runs.json").unlink()
    assert records.input_problems(root, registered) == [
        f"{records.RECORDS}/x: its files differ from the last commit (runs.json), so what"
        " --check reads isn't what git recorded"
    ]
    git(root, "commit", "-q", "-am", "delete the runs")
    assert records.input_problems(root, registered) == [
        f"{records.RECORDS}/x: the last commit holds no runs.json"
    ]


def test_record_folders_come_from_git_and_the_working_tree(tmp_path: Path) -> None:
    root, _ = repo(tmp_path)
    record(root)
    (root / records.RECORDS / "x" / "runs.json").unlink()
    write_record(root / records.RECORDS / "new")
    found = records.record_folders(root)
    assert found == [root / records.RECORDS / "new", root / records.RECORDS / "x"]


def test_a_non_ascii_record_folder_is_followed_and_named_plainly(tmp_path: Path) -> None:
    """git quotes non-ASCII paths unless told not to, and a quoted path finds no history."""
    root, registered = repo(tmp_path)
    change_the_code(root)
    write_record(root / records.RECORDS / "old")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "record under another name")
    recorded = git(root, "rev-parse", "HEAD")
    change_the_code(root, "1")
    git(root, "mv", f"{records.RECORDS}/old", f"{records.RECORDS}/rés")
    git(root, "commit", "-q", "-m", "move the record")
    (root / records.RECORDS / "rés" / "é.json").write_text("{}\n", encoding="utf-8")
    assert records.input_problems(root, registered) == [
        f"{records.RECORDS}/rés: its run inputs at {recorded[:12]}, a commit that changed its"
        " files, differ from the registration commit's (src)",
        f"{records.RECORDS}/rés: its files differ from the last commit (é.json), so what"
        " --check reads isn't what git recorded",
    ]


def side_branch(root: Path, registered: str) -> str:
    """Start a branch at the registration commit and return the branch to merge back into."""
    home = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    git(root, "checkout", "-q", "-b", "side", registered)
    return home


def merge_side(root: Path, home: str) -> None:
    git(root, "checkout", "-q", home)
    git(root, "merge", "-q", "--no-ff", "-m", "merge side", "side")


def test_a_record_hidden_behind_a_merge_is_still_checked(tmp_path: Path) -> None:
    """The same record written on a side branch from other code: the merge's record files
    equal its first parent's, and git's default history drops the side branch."""
    root, registered = repo(tmp_path)
    record(root)
    home = side_branch(root, registered)
    change_the_code(root)
    record(root)
    hidden = git(root, "rev-parse", "HEAD")
    change_the_code(root, "1")
    merge_side(root, home)
    assert records.input_problems(root, registered) == [
        f"{records.RECORDS}/x: its run inputs at {hidden[:12]}, a commit that changed its"
        " files, differ from the registration commit's (src)"
    ]


def test_a_merge_that_leaves_the_records_as_the_first_parent_had_them_passes(
    tmp_path: Path,
) -> None:
    """Like merging main into a branch that holds the records: the code moves, the records
    don't."""
    root, registered = repo(tmp_path)
    record(root)
    home = side_branch(root, registered)
    change_the_code(root)
    merge_side(root, home)
    assert records.input_problems(root, registered) == []


def test_a_merge_that_brings_the_records_from_the_side_passes(tmp_path: Path) -> None:
    """Recorded on a side branch from the registered code, merged after the code moved on: the
    side's own commit is checked, and the merge only carries its records."""
    root, registered = repo(tmp_path)
    home = side_branch(root, registered)
    record(root)
    git(root, "checkout", "-q", home)
    change_the_code(root)
    git(root, "merge", "-q", "--no-ff", "-m", "merge side", "side")
    assert records.input_problems(root, registered) == []


def test_a_side_branch_change_to_a_file_gone_by_the_merge_is_still_checked(
    tmp_path: Path,
) -> None:
    """A file written into the record folder from other code and deleted before the merge has
    no path at HEAD to follow, so only a walk of every parent finds it."""
    root, registered = repo(tmp_path)
    record(root)
    home = side_branch(root, registered)
    change_the_code(root)
    notes = root / records.RECORDS / "x" / "notes.json"
    notes.parent.mkdir(parents=True)
    notes.write_text("{}\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "a note in the record folder")
    hidden = git(root, "rev-parse", "HEAD")
    change_the_code(root, "1")
    git(root, "rm", "-q", f"{records.RECORDS}/x/notes.json")
    git(root, "commit", "-q", "-m", "drop the note")
    merge_side(root, home)
    assert records.input_problems(root, registered) == [
        f"{records.RECORDS}/x: its run inputs at {hidden[:12]}, a commit that changed its"
        " files, differ from the registration commit's (src)"
    ]
