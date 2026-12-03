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

from everyheir import cypher, refusals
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
    def built_here(tree: Path, loaded: object = None) -> None:
        raise LookupError(f"registered_values({tree.name})")

    monkeypatch.setattr(records, "registered_values", built_here)
    with pytest.raises(LookupError, match="registered_values"):
        records.check_at_registration(REPO_ROOT)


def reword_a_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    """A later engine change: a refusal's fix is reworded, so every replayed tool call that
    refuses with that code replies with other text than the run recorded."""
    reason, _ = refusals.WORDING["survivorship_unclear"]
    monkeypatch.setitem(refusals.WORDING, "survivorship_unclear", (reason, "A reworded fix."))


def test_an_engine_change_after_registration_does_not_fail_the_old_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reword_a_fix(monkeypatch)
    book = load_rules()
    live, _ = records.check(REPO_ROOT, cases.case_list(REPO_ROOT, book), book)
    assert any("replied otherwise when replayed" in p for p in live), "the change should show"
    problems, lines = records.check_at_registration(REPO_ROOT)
    assert problems == []
    assert any(line.startswith(f"{records.RECORDS}/2026-12-02-full ") for line in lines)


def test_the_registered_check_reports_what_the_registration_code_finds(tmp_path: Path) -> None:
    """The replay still runs: a recorded reply edited after the run fails the check, found by
    the registration commit's own code."""
    root = clone(tmp_path)
    path = root / records.RECORDS / "2026-12-02-full" / "runs.json"
    runs = json.loads(path.read_text(encoding="utf-8"))
    row = next(r for r in runs if r["arm"] == "B" and r["status"] == "scored")
    row["output"][-1]["reply"] = {"refused": []}
    path.write_text(json.dumps(runs, indent=2) + "\n", encoding="utf-8")
    problems, _ = records.check_at_registration(root)
    label = f"{records.RECORDS}/2026-12-02-full: {row['family']} arm B run {row['run']}"
    assert f"{label}: tool call {len(row['output'])} replied otherwise when replayed" in problems


def test_registration_code_that_cant_run_is_a_problem_not_a_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(tree: Path, loaded: object = None) -> None:
        raise records.RegistrationTreeError("the registration commit's code could not run: x")

    monkeypatch.setattr(records, "registered_values", broken)
    problems, _ = records.check_at_registration(REPO_ROOT)
    assert problems == ["the registration commit's code could not run: x"]


def test_registration_code_that_skips_a_run_is_a_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An answer that leaves a run unchecked stops the check instead of passing it."""
    liar = tmp_path / "recheck.py"
    liar.write_text(
        records.RECHECK.read_text(encoding="utf-8")
        + "\n\n_values = values\n\n\ndef values(*args, **kwargs):\n"
        "    found = _values(*args, **kwargs)\n"
        "    for rows in found['runs'].values():\n        rows.pop()\n    return found\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(records, "RECHECK", liar)
    problems, _ = records.check_at_registration(REPO_ROOT)
    assert len(problems) == 1
    assert problems[0].startswith(
        f"the registration commit's code did not check every run in {records.RECORDS}/"
    )


def test_a_null_answer_for_a_listed_run_is_a_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = f"{records.RECORDS}/2026-12-02"
    child = tmp_path / "recheck.py"
    child.write_text(
        records.RECHECK.read_text(encoding="utf-8") + "\n\n_values = values\n\ndef values(*args):\n"
        "    answer = _values(*args)\n"
        f"    answer['runs'][{name!r}][:2] = [None, []]\n"
        "    return answer\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(records, "RECHECK", child)
    problems, _ = records.check_at_registration(REPO_ROOT)
    label = f"{name}: bell-v-carter arm A run 1"
    assert problems == [f"{label}: the registration commit's code skipped this run"]


@pytest.mark.parametrize("change", ["del totals['held_out']", "totals['held_out'] = {}"])
def test_a_re_score_missing_an_arm_is_a_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    name = f"{records.RECORDS}/2026-12-02"
    child = tmp_path / "recheck.py"
    child.write_text(
        records.RECHECK.read_text(encoding="utf-8") + "\n\n_values = values\n\ndef values(*args):\n"
        "    answer = _values(*args)\n"
        f"    totals = answer['rescored'][{name!r}]\n"
        f"    {change}\n"
        "    return answer\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(records, "RECHECK", child)
    problems, _ = records.check_at_registration(REPO_ROOT)
    assert f"{name}: the re-score has no totals for every arm in held_out" in problems


def test_a_registration_tree_timeout_is_a_registration_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def timeout(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired("git", 120)

    monkeypatch.setattr(subprocess, "run", timeout)
    with (
        pytest.raises(records.RegistrationTreeError, match="timed out"),
        records.registered_tree(tmp_path, "0" * 40),
    ):
        pass


def test_a_registration_child_timeout_is_a_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def timeout(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired("python", 1800)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(records.RegistrationTreeError, match="timed out"):
        records.registered_values(tmp_path)


@pytest.mark.parametrize(
    "answer",
    [
        [],
        {"runs": [], "rescored": {}},
        {"runs": {"pilot": {}}, "rescored": {}},
        {"runs": {}, "rescored": []},
        {"runs": {"pilot": [{}]}, "rescored": {"pilot": {}}},
        {"runs": {"pilot": [""]}, "rescored": {"pilot": {}}},
        {"runs": {"pilot": [0]}, "rescored": {"pilot": {}}},
        {"runs": {"pilot": [[1]]}, "rescored": {"pilot": {}}},
        {"runs": {"pilot": [None]}, "rescored": {"pilot": None}},
    ],
    ids=[
        "non-object",
        "runs-not-object",
        "run-set-not-list",
        "rescored-not-object",
        "verdict-object",
        "verdict-string",
        "verdict-number",
        "verdict-not-strings",
        "rescored-set-null",
    ],
)
def test_an_invalid_registration_child_answer_is_a_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: object
) -> None:
    if isinstance(answer, dict):
        answer = {
            "listed": {"held_out": [], "development": [], "left_out": []},
            "prompts": {},
            "config": {},
            **answer,
        }
    result = subprocess.CompletedProcess(["python"], 0, stdout=json.dumps(answer), stderr="")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: result)
    with pytest.raises(records.RegistrationTreeError):
        records.registered_values(tmp_path)
