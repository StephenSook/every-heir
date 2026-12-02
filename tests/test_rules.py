"""A rule era is usable only when its own quotes prove it, every time the rules load."""

from __future__ import annotations

import copy
import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from everyheir.quotes import manifest_files
from everyheir.rules import REPO_ROOT, check_people, load_rules, quotes_digest, verify_era

RULES_FILE = REPO_ROOT / "rules" / "georgia.json"


def raw_eras() -> list[dict[str, Any]]:
    data: dict[str, Any] = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    eras: list[dict[str, Any]] = data["eras"]
    return eras


def current_era_raw() -> dict[str, Any]:
    return copy.deepcopy(next(e for e in raw_eras() if e["id"] == "ga-ocga-53-2-1"))


def test_current_georgia_statute_is_verified_from_its_quotes() -> None:
    book = load_rules()
    era = book.era("ga-ocga-53-2-1")
    assert era.verified, era.problems
    assert era.problems == ()
    assert era.spouse is not None
    assert (era.spouse.floor_num, era.spouse.floor_den) == (1, 3)
    assert era.start == date(1998, 1, 1)
    assert era.end == date(2022, 7, 1)


def test_era_with_no_quotes_is_refused_as_unverified() -> None:
    era = load_rules().era("ga-before-1998")
    assert not era.verified
    assert any("no quote" in p for p in era.problems)


def test_a_quote_missing_from_its_source_unverifies_the_era() -> None:
    raw = current_era_raw()
    raw["quotes"][0]["text"] = raw["quotes"][0]["text"].replace("one-third", "one-fourth")
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("spouse-and-descendants" in p and "not found" in p for p in problems)


def test_a_parameter_the_quote_does_not_state_unverifies_the_era() -> None:
    raw = current_era_raw()
    raw["evidence"]["spouse.floor"]["says"] = "shall not be less than a one-fourth share"
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("spouse.floor" in p for p in problems)


def test_a_parameter_with_no_evidence_unverifies_the_era() -> None:
    raw = current_era_raw()
    del raw["evidence"]["spouse.floor"]
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("spouse.floor" in p and "no evidence" in p for p in problems)


@pytest.mark.parametrize(
    "line", ["spouse-and-descendants", "spouse-alone", "children-first-degree"]
)
def test_an_era_must_quote_the_line_behind_each_kind_of_share(line: str) -> None:
    raw = current_era_raw()
    raw["quotes"] = [q for q in raw["quotes"] if q["id"] != line]
    for item in raw["evidence"].values():
        if item["quote"] == line:
            item["quote"] = "effective-date"
            item["says"] = "effective January 1, 1998"
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any(line in p and "share" in p for p in problems)


def test_an_edited_source_file_unverifies_the_era(tmp_path: Path) -> None:
    for folder in ("rules", "sources"):
        shutil.copytree(REPO_ROOT / folder, tmp_path / folder)
    extract = tmp_path / "sources" / "ocga" / "r85" / "53-2-1.txt"
    extract.write_text(extract.read_text(encoding="utf-8") + " extra words\n", encoding="utf-8")
    era = load_rules(tmp_path).era("ga-ocga-53-2-1")
    assert not era.verified
    assert any("sha256" in p for p in era.problems)


def test_rules_file_matches_its_frozen_hash() -> None:
    book = load_rules()
    frozen = json.loads((REPO_ROOT / "rules" / "frozen.json").read_text(encoding="utf-8"))
    assert book.sha256 == frozen["sha256"], "rules changed since the freeze; re-freeze deliberately"


@pytest.mark.parametrize(
    ("died_from", "died_to", "expected"),
    [
        (date(2010, 5, 1), date(2010, 5, 1), "ga-ocga-53-2-1"),
        (date(1975, 1, 1), date(1975, 12, 31), "ga-before-1998"),
    ],
)
def test_era_lookup_by_death_date(died_from: date, died_to: date, expected: str) -> None:
    eras = load_rules().covering(died_from, died_to)
    assert [e.id for e in eras] == [expected]


def test_a_death_date_range_across_an_era_boundary_is_covered_by_no_single_era() -> None:
    book = load_rules()
    assert book.covering(date(1997, 6, 1), date(1998, 6, 1)) == []
    assert len(book.overlapping(date(1997, 6, 1), date(1998, 6, 1))) == 2


def test_an_annotation_can_never_count_as_statute_text() -> None:
    """The Code file prints editor's notes beside the law. Quoting one must unverify the era."""
    raw = current_era_raw()
    raw["quotes"].append(
        {
            "id": "editors-note",
            "source": "ocga-r85-title53",
            "file": "sources/ocga/r85/title53-chapter2-notes.txt",
            "text": "This chapter was effective January 1, 1998",
        }
    )
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("editors-note" in p and "annotation" in p for p in problems)


def test_every_source_file_says_whether_it_is_statute_annotation_or_opinion() -> None:
    files = manifest_files(REPO_ROOT)
    assert files
    assert {f.span for f in files.values()} <= {"statute", "annotation", "opinion"}
    assert files["sources/ocga/r85/53-2-1.txt"].span == "statute"
    assert files["sources/ocga/r85/title53-chapter2-notes.txt"].span == "annotation"


def test_the_current_era_is_person_checked_on_every_quote() -> None:
    era = load_rules().era("ga-ocga-53-2-1")
    assert era.person_checked, era.person_problems


def test_an_era_with_no_quotes_is_not_person_checked() -> None:
    assert not load_rules().era("ga-before-1998").person_checked


def test_a_quote_no_check_covers_leaves_the_era_unchecked() -> None:
    raw = current_era_raw()
    for check in raw["person_checks"]:
        if "effective-date" in check["quotes"]:
            check["quotes"].remove("effective-date")
    checked, problems = check_people(raw)
    assert not checked
    assert any("effective-date" in p for p in problems)


def test_a_check_recorded_against_other_quote_text_does_not_count() -> None:
    raw = current_era_raw()
    for check in raw["person_checks"]:
        check["quotes_sha256"] = "0" * 64
    checked, problems = check_people(raw)
    assert not checked
    assert any("changed since" in p for p in problems)


def test_a_check_without_who_or_when_does_not_count() -> None:
    raw = current_era_raw()
    for check in raw["person_checks"]:
        del check["checked_at"]
    checked, problems = check_people(raw)
    assert not checked
    assert any("checked_at" in p for p in problems)


def test_the_quote_digest_length_prefixes_each_part() -> None:
    a = [{"id": "q", "file": "ab", "text": "c"}]
    b = [{"id": "q", "file": "a", "text": "bc"}]
    assert quotes_digest(a, ["q"]) != quotes_digest(b, ["q"])


def test_a_gap_era_needs_a_code_and_a_reason_and_holds_no_rule() -> None:
    gap = {"id": "g", "title": "gap", "from": "1968-04-08", "to": "1969-07-01"}
    assert verify_era({**gap, "gap": {"code": "c", "reason": "r"}}, REPO_ROOT) == (True, [])
    verified, problems = verify_era({**gap, "gap": {"code": "c"}}, REPO_ROOT)
    assert not verified and any("code and a reason" in p for p in problems)
    raw = {**gap, "gap": {"code": "c", "reason": "r"}, "descendants": "per_stirpes"}
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified and any("holds no rule" in p for p in problems)


def test_unsettled_line_counts_need_their_own_evidence() -> None:
    raw = current_era_raw()
    raw["spouse"]["unsettled_line_counts"] = [5]
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("spouse.unsettled_line_counts: no evidence" in p for p in problems)
    raw["evidence"]["spouse.unsettled_line_counts"] = {
        "quote": "spouse-and-descendants",
        "says": "shall not be less than a one-third share",
    }
    assert verify_era(raw, REPO_ROOT) == (True, [])
