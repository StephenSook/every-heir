"""The with/without-graph model test, checked with no key and no network.

Every test here runs offline. A keyed run is never made from the test suite."""

from __future__ import annotations

import json
from fractions import Fraction
from typing import Any

import pytest

from everyheir import court_check as cc
from everyheir import sealed
from everyheir.families import expected_figures
from everyheir.modeltest import cases
from everyheir.rules import REPO_ROOT

HELD_OUT_CASES = [
    "bell-v-carter",
    "frady-v-irvin",
    "jones-v-alexander",
    "payton-v-johnson",
    "roach-v-roach",
]


def answers() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((REPO_ROOT / cc.ANSWERS).read_text(encoding="utf-8"))
    return data["families"]  # type: ignore[no-any-return]


def test_case_list_ignores_court_check_result(monkeypatch: pytest.MonkeyPatch) -> None:
    """The list is every held-out family whose deaths all fall in verified eras and that has a
    court figure: matched, mismatched and refused alike. Nothing the check computed is read."""

    def no_result(*_: Any, **__: Any) -> Any:
        raise AssertionError("the case list read a court check result")

    for name in ("run", "replay", "check_family", "check_figures"):
        monkeypatch.setattr(cc, name, no_result)
    monkeypatch.setattr(sealed, "recompute", no_result)
    listed = cases.select(REPO_ROOT)
    assert list(listed.held_out) == HELD_OUT_CASES
    assert list(listed.development) == ["reed-v-norman"]
    assert dict(listed.left_out) == {
        "brittain-bros-v-davis": "no court figure to score",
        "gigger-v-white": "era not verified: ga-1982-unread",
        "hughes-v-heard": "no court figure to score",
    }


def test_both_matched_and_refused_families_are_in_the_list() -> None:
    verdicts = {f.id: f.verdict for f in sealed.recompute(REPO_ROOT).families}
    listed = [c.family for c in cases.case_list(REPO_ROOT).held_out]
    assert {verdicts[f] for f in listed} == {"matched", "refused"}


def test_targets_are_the_court_checks_decided_figures() -> None:
    found = answers()
    for case in cases.case_list(REPO_ROOT).held_out:
        decided = [f for f in expected_figures(found[case.family]) if f.figure_kind in cc.DECIDED]
        assert [(t.tract, t.as_of, t.owners, t.figure_kind) for t in case.targets] == [
            (f.tract, f.as_of, f.owners, f.figure_kind) for f in decided
        ]
        assert [t.court for t in case.targets] == [f.share for f in decided]
        assert [t.id for t in case.targets] == [
            f"{case.family}:{n}" for n in range(1, len(decided) + 1)
        ]


def test_truth_comes_from_the_sealed_record() -> None:
    """A figure the sealed blind run decided has the court's share as its truth. A figure it
    refused has the truth "cannot determine", with the sealed codes as the accepted ones."""
    record = {f.id: f for f in sealed.recompute(REPO_ROOT).families}
    shares, refusals = 0, 0
    for case in cases.case_list(REPO_ROOT).held_out:
        figures = [f for f in record[case.family].figures if f.figure_kind in cc.DECIDED]
        for target, figure in zip(case.targets, figures, strict=True):
            if figure.verdict == "refused":
                assert target.truth_share is None
                assert target.accepted_codes == figure.codes
                refusals += 1
            else:
                assert target.truth_share == figure.expected == target.court
                assert target.accepted_codes == ()
                shares += 1
    assert (shares, refusals) == (3, 4)


def test_reed_is_a_development_block_of_court_figures() -> None:
    (reed,) = cases.case_list(REPO_ROOT).development
    raw = json.loads((REPO_ROOT / "families" / "reed-v-norman.json").read_text())
    decided = [f for f in expected_figures(raw["expected"]) if f.figure_kind in cc.DECIDED]
    assert len(reed.targets) == len(decided) == 9
    assert all(t.truth_share == t.court for t in reed.targets)
    assert {t.label for t in reed.targets} == {
        cc.KIND_LABELS["court"],
        cc.KIND_LABELS["claim_upheld"],
    }
    jc = next(t for t in reed.targets if t.owners == ("jc-reed",))
    assert jc.truth_share == Fraction(5, 8)


def test_the_committed_scoring_file_is_the_one_the_cases_give() -> None:
    committed = json.loads((REPO_ROOT / cases.SCORING).read_text(encoding="utf-8"))
    assert committed == cases.scoring_document(REPO_ROOT)
    assert committed["held_out_targets"] == 7
