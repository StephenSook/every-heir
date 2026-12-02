"""`everyheir check-opinions`: the one-command court check, and its committed results."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from everyheir import cli
from everyheir import court_check as cc
from everyheir.rules import REPO_ROOT
from test_court_check import held_out_root, seal


@pytest.mark.parametrize("development", [False, True])
def test_committed_results_equal_a_fresh_run(development: bool) -> None:
    path = REPO_ROOT / cc.RESULTS[development]
    committed = json.loads(path.read_text(encoding="utf-8"))
    fresh = cc.run_json(cc.run(REPO_ROOT, development=development))
    assert committed == fresh, (
        f"rerun: everyheir check-opinions --write{' --development' * development}"
    )


def test_check_opinions_prints_each_family_and_the_summary(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["check-opinions", "--development"]) == 0
    out = capsys.readouterr().out
    assert "Not legal advice." in out
    assert "Reed v. Norman, 157 Ga. 183 (1924), development set" in out
    assert "figures a court decided: 9 of 9 matched" in out
    assert "the equal split matched 0 of 9" in out


def unchecked_root(tmp_path: Path) -> Path:
    """A copy of the repo's rules, sources, Cypher and families with the 1863 era's person
    checks removed, for tests of the release gate."""
    for folder in ("rules", "sources", "cypher", "families"):
        shutil.copytree(REPO_ROOT / folder, tmp_path / folder)
    path = tmp_path / "rules" / "georgia.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    next(e for e in data["eras"] if e["id"] == "ga-1863-widow-elects")["person_checks"] = []
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return tmp_path


def test_release_mode_refuses_eras_no_person_has_checked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["check-opinions"], root=unchecked_root(tmp_path)) == 0
    out = capsys.readouterr().out
    assert "refused: not_person_checked" in out
    assert "0 of 9 matched, 0 mismatched, 9 refused" in out


def test_sealing_is_refused_before_the_answers_hash_is_committed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, _ = held_out_root(tmp_path)
    assert cli.main(["check-opinions", "--seal"], root=root) == 2
    assert "commit the answers hash" in capsys.readouterr().err
    assert not (root / cc.SEALED_RECORD).exists()


def test_the_documented_reveal_exits_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, answers = held_out_root(tmp_path)
    body = seal(root, answers)
    assert cli.main(["check-opinions", "--development", "--seal"], root=root) == 0
    (root / cc.ANSWERS).write_bytes(body)
    assert cli.main(["check-opinions", "--development"], root=root) == 0
    captured = capsys.readouterr()
    assert "refused by the loader" not in captured.err
    assert "answers revealed; blind: yes" in captured.out


def test_require_match_fails_while_any_decided_figure_is_not_matched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = unchecked_root(tmp_path)
    assert cli.main(["check-opinions", "--require-match"], root=root) == 1
    assert "not every figure a court decided matched" in capsys.readouterr().err
    assert cli.main(["check-opinions", "--development", "--require-match"], root=root) == 0
    assert cli.main(["check-opinions", "--require-match"]) == 0
