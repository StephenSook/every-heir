"""`everyheir check-opinions`: the one-command court check, and its committed results."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from everyheir import cli
from everyheir import court_check as cc
from everyheir.rules import REPO_ROOT
from test_court_check import digests_file, held_out_root, seal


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
    assert out.splitlines()[0] == "Every Heir court check. Georgia only. Not legal advice."
    # A held-out case was predicted at the seal, before its answers came in. "Not seen before"
    # read as a contradiction of the rerun's "after the seal" line below it.
    assert "Bell v. Carter, 138 Ga. 530 (1912), held-out set, predicted before the court's" in out
    assert "not seen before" not in out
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
    refreeze(tmp_path)
    return tmp_path


def refreeze(root: Path) -> None:
    """Freeze a copied rules file as it now stands, as scripts/freeze_rules.py would."""
    current = root / cc.CURRENT
    data = json.loads(current.read_text(encoding="utf-8"))
    data["sha256"] = hashlib.sha256((root / "rules" / "georgia.json").read_bytes()).hexdigest()
    current.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def test_check_opinions_prints_no_score_when_the_rules_differ_from_the_freeze(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for folder in ("rules", "sources", "cypher", "families"):
        shutil.copytree(REPO_ROOT / folder, tmp_path / folder)
    path = tmp_path / "rules" / "georgia.json"
    path.write_bytes(path.read_bytes() + b"\n")
    assert cli.main(["check-opinions"], root=tmp_path) == 2
    captured = capsys.readouterr()
    assert "rules/current.json" in captured.err
    assert "matched" not in captured.out
    refreeze(tmp_path)
    assert cli.main(["check-opinions"], root=tmp_path) == 0
    assert "9 of 9 matched" in capsys.readouterr().out


def test_release_mode_refuses_eras_no_person_has_checked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["check-opinions"], root=unchecked_root(tmp_path)) == 0
    out = capsys.readouterr().out
    assert "refused: not_person_checked" in out
    assert "0 of 9 matched, 0 mismatched, 9 refused (not_person_checked: 9);" in out


def test_the_headline_names_no_refusal_reason_when_nothing_was_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["check-opinions"]) == 0
    assert "9 of 9 matched, 0 mismatched, 0 refused; the equal split" in capsys.readouterr().out


def test_the_summary_json_counts_each_refusal_code(tmp_path: Path) -> None:
    root = unchecked_root(tmp_path)
    run = cc.run(root)
    summary = cc.summarize(run.families, "development")
    assert summary.refused_codes == {"not_person_checked": 9}
    assert cc.run_json(run)["summary"]["development"]["refused_codes"] == {"not_person_checked": 9}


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
    digests_file(root)
    engine = cc.engine_sha256()
    assert cli.main(["check-opinions", "--seal", "--engine", engine], root=root) == 0
    (root / cc.ANSWERS).write_bytes(body)
    assert cli.main(["check-opinions"], root=root) == 0
    captured = capsys.readouterr()
    assert "refused by the loader" not in captured.err
    assert "answers revealed; unchanged since the seal\n" in captured.out
    assert "held-out set: 1 family; figures a court decided: 9 of 9 matched" in captured.out


def test_the_seal_gate_names_every_problem_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, answers = held_out_root(tmp_path)
    seal(root, answers)
    assert cli.main(["check-opinions", "--development", "--seal"], root=root) == 2
    err = capsys.readouterr().err
    for want in ("release mode only", "give the engine digest", cc.FAMILY_DIGESTS):
        assert want in err
    assert not (root / cc.SEALED_RECORD).exists()


def test_a_rerun_is_labelled_and_kept_out_of_the_held_out_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, answers = held_out_root(tmp_path)
    body = seal(root, answers)
    digests_file(root)
    assert cli.main(["check-opinions", "--seal", "--engine", cc.engine_sha256()], root=root) == 0
    record_path = root / cc.SEALED_RECORD
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["engine_sha256"] = "0" * 64
    record_path.write_text(json.dumps(record), encoding="utf-8")
    (root / cc.ANSWERS).write_bytes(body)
    capsys.readouterr()
    assert cli.main(["check-opinions"], root=root) == 0
    out = capsys.readouterr().out
    assert "answers revealed; rerun after the seal" in out
    assert "held-out set:" not in out
    rerun = "Rerun with the current engine (after the seal): 1 family; figures a court decided"
    assert rerun in out
    assert "  after the seal: the engine changed since sealing" in out
    assert "Held-out test (engine" not in out  # a copied root carries no seal pin
    assert "as the sealed run:" not in out
    assert "from the sealed run:" not in out
    # With no sealed run to compare, the plain sentence claims nothing.
    assert "verdicts are the same" not in out
    assert cli.main(["check-opinions", "--seal", "--engine", cc.engine_sha256()], root=root) == 2
    assert json.loads(record_path.read_text(encoding="utf-8"))["engine_sha256"] == "0" * 64


def test_require_match_fails_while_any_decided_figure_is_not_matched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = unchecked_root(tmp_path)
    # Reed alone: release refuses the unchecked era, development lets it through.
    for path in (root / "families").iterdir():
        if path.name != "reed-v-norman.json":
            path.unlink()
    assert cli.main(["check-opinions", "--require-match"], root=root) == 1
    assert "not every figure a court decided matched" in capsys.readouterr().err
    assert cli.main(["check-opinions", "--development", "--require-match"], root=root) == 0
    capsys.readouterr()
    # The repo itself after the reveal: 4 held-out figures a court decided are refused.
    assert cli.main(["check-opinions", "--require-match"]) == 1
    assert "not every figure a court decided matched" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("codes", "shown"),
    [
        (("survivorship_unclear",) * 5, "refused: survivorship_unclear x5"),
        (("election_unknown",), "refused: election_unknown"),
        (
            ("spouse_not_covered", "election_unknown"),
            "refused: spouse_not_covered, election_unknown",
        ),
        (("b", "a", "b", "c", "a", "b"), "refused: b x3, a x2, c"),
    ],
)
def test_a_refused_death_lists_each_code_once_with_its_count(
    codes: tuple[str, ...], shown: str
) -> None:
    outcome = cc.DeathOutcome("p", False, None, False, codes, ("m",) * len(codes))
    assert cli._death_line(outcome, 1) == f"    p  {shown}"


def test_the_bell_death_line_reads_survivorship_unclear_x5(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["check-opinions"]) == 0
    lines = [x for x in capsys.readouterr().out.splitlines() if "mary-a-carter" in x]
    assert lines and lines[0].endswith("refused: survivorship_unclear x5")


def test_the_header_says_predicted_only_for_a_held_out_case_with_a_sealed_entry() -> None:
    """The seen_before_freeze flag records when the builder saw the figures, not that a
    prediction was saved. Only a held-out case the seal holds was predicted before its answers."""
    from dataclasses import replace

    from everyheir import court_check as cc

    run = cc.run(REPO_ROOT)
    predicted = "predicted before the court's answer file was added"
    bell = next(c for c in run.families if c.id == "bell-v-carter")
    reed = next(c for c in run.families if c.set == "development")
    assert predicted in cli.family_lines(bell)[0]
    assert predicted not in cli.family_lines(replace(reed, seen_before_freeze=False))[0]
    unsealed = replace(bell, not_blind_because=("the sealed record has no entry for this family",))
    assert predicted not in cli.family_lines(unsealed)[0]


def test_engine_without_seal_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    """--engine names the digest a seal is checked against. Without --seal it was dropped in
    silence, so a reader could think the digest had been checked."""
    with pytest.raises(SystemExit) as stopped:
        cli.main(["check-opinions", "--engine", "0" * 64])
    assert stopped.value.code == 2
    assert "--engine needs --seal" in capsys.readouterr().err


def test_a_plain_sentence_says_what_changed_above_the_after_the_seal_reasons(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The reasons say the sealed prediction "differs from the replay", which reads like a broken
    seal. The line above them says what changed after the seal and that every court-decided
    verdict is the same, computed from the replay and the seal, figure by figure."""
    assert cli.main(["check-opinions"]) == 0
    lines = capsys.readouterr().out.splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith("  after the seal: "))
    assert lines[at - 1] == (
        "  After the seal, the engine (each change is listed in docs/CHANGES-AFTER-SEAL.md) and"
        " the rules changed, so the replay's deaths and holdings differ in detail from the sealed"
        " prediction. All 7 court-decided verdicts are the same."
    )
    assert any(line.startswith("  Same verdict on every court-decided figure") for line in lines)


@pytest.mark.parametrize(
    ("why", "said"),
    [
        (
            [
                "the engine changed since sealing",
                "the sealed prediction deaths differs from the replay",
            ],
            "  After the seal, the engine (each change is listed in docs/CHANGES-AFTER-SEAL.md)"
            " changed, so the replay's deaths and holdings differ in detail from the sealed"
            " prediction. All 7 court-decided verdicts are the same.",
        ),
        (
            [
                "the rules changed since sealing",
                "the sealed prediction baseline_deaths differs from the replay",
            ],
            "  After the seal, the rules changed, and the replay's deaths and holdings match the"
            " sealed prediction. All 7 court-decided verdicts are the same.",
        ),
        (["the family file changed since sealing"], None),
    ],
)
def test_the_after_the_seal_line_says_only_what_the_reasons_show(
    why: list[str], said: str | None
) -> None:
    """The rules point to no change list (the doc lists the engine's), the equal-split baseline
    alone is not a difference in the deaths or holdings, and with neither input changed there's
    no line."""
    assert cli.after_the_seal(why, 7) == said
