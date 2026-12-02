"""`everyheir check-opinions`: the one-command court check, and its committed results."""

from __future__ import annotations

import json

import pytest

from everyheir import cli
from everyheir import court_check as cc
from everyheir.rules import REPO_ROOT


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


def test_release_mode_refuses_eras_no_person_has_checked(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["check-opinions"]) == 0
    out = capsys.readouterr().out
    assert "refused: not_person_checked" in out
    assert "0 of 9 matched, 0 mismatched, 9 refused" in out


def test_sealing_is_refused_before_the_answers_hash_is_committed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert not (REPO_ROOT / cc.ANSWERS_SHA256).exists()
    assert cli.main(["check-opinions", "--seal"]) == 2
    assert "commit the answers hash" in capsys.readouterr().err
    assert not (REPO_ROOT / cc.SEALED_RECORD).exists()
