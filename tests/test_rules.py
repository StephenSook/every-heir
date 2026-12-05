"""A rule era is usable only when its own quotes prove it, every time the rules load."""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from everyheir import court_check
from everyheir.quotes import manifest_files
from everyheir.rules import (
    REPO_ROOT,
    check_people,
    load_rules,
    quotes_digest,
    verify_era,
    verify_survivorship,
)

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
    era = load_rules().era("ga-before-1863")
    assert not era.verified
    assert any("no quote" in p for p in era.problems)


@pytest.mark.parametrize("era_id", ["ga-1982-ocga-53-4-2", "ga-1985-ocga-53-4-2"])
def test_the_new_code_eras_verify_and_carry_a_person_check(era_id: str) -> None:
    era = load_rules().era(era_id)
    assert era.verified, era.problems
    assert era.person_checked, era.person_problems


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


def test_rules_file_matches_its_current_hash() -> None:
    current = json.loads((RULES_FILE.parent / "current.json").read_bytes())
    assert load_rules().sha256 == current["sha256"]


def test_frozen_rules_hash_matches_the_sealed_rules_hash() -> None:
    sealed_hash = json.loads((REPO_ROOT / court_check.SEALED_RECORD).read_bytes())["rules_sha256"]
    assert court_check.frozen_sha256(REPO_ROOT) == sealed_hash


def test_freezing_new_rules_preserves_the_seal_and_records_each_change(tmp_path: Path) -> None:
    rules = tmp_path / "rules"
    scripts = tmp_path / "scripts"
    rules.mkdir()
    scripts.mkdir()
    script = scripts / "freeze_rules.py"
    shutil.copy(REPO_ROOT / "scripts" / script.name, script)
    frozen = rules / "frozen.json"
    shutil.copy(RULES_FILE.parent / frozen.name, frozen)
    sealed_bytes = frozen.read_bytes()
    previous = json.loads(sealed_bytes)
    assert court_check.current_sha256(tmp_path) == previous["sha256"]
    for version in ("first change", "second change"):
        (rules / "georgia.json").write_text(version)
        subprocess.run([sys.executable, str(script), version], check=True)
        assert frozen.read_bytes() == sealed_bytes
        current = json.loads((rules / "current.json").read_bytes())
        assert current["history"] == [
            *previous["history"],
            {k: previous[k] for k in ("sha256", "frozen_on", "reason")},
        ]
        assert current["sha256"] == hashlib.sha256(version.encode()).hexdigest()
        assert current["reason"] == version
        assert court_check.current_sha256(tmp_path) == current["sha256"]
        previous = current


@pytest.mark.parametrize(
    ("died_from", "died_to", "expected"),
    [
        (date(2010, 5, 1), date(2010, 5, 1), "ga-ocga-53-2-1"),
        (date(1975, 1, 1), date(1975, 12, 31), "ga-1969-widow-takes"),
        (date(1898, 1, 1), date(1899, 12, 31), "ga-1863-widow-elects"),
        (date(1968, 6, 1), date(1968, 6, 1), "ga-1968-gap"),
        (date(1990, 1, 1), date(1990, 1, 1), "ga-1985-ocga-53-4-2"),
        (date(1850, 1, 1), date(1850, 1, 1), "ga-before-1863"),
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
    assert not load_rules().era("ga-before-1863").person_checked


def test_a_quote_no_check_covers_leaves_the_era_unchecked() -> None:
    raw = current_era_raw()
    for check in raw["person_checks"]:
        if "effective-date" in check["quotes"]:
            check["quotes"].remove("effective-date")
    checked, problems = check_people(raw)
    assert not checked
    assert any("effective-date" in p for p in problems)


def test_a_superseded_check_neither_counts_nor_blocks() -> None:
    """The checks made before the nearest-degree quotes were added are kept as records, marked
    superseded: removing them changes nothing, and one alone covers nothing."""
    raw = current_era_raw()
    earlier = [c for c in raw["person_checks"] if c.get("superseded")]
    assert earlier and all(c["superseded"] == "2026-12-04" for c in earlier)
    assert check_people(raw)[0]
    without = copy.deepcopy(raw)
    without["person_checks"] = [c for c in raw["person_checks"] if not c.get("superseded")]
    assert check_people(without) == check_people(raw)
    alone = copy.deepcopy(raw)
    alone["person_checks"] = earlier
    checked, problems = check_people(alone)
    assert not checked
    assert problems == [f"no recorded check covers quotes {sorted(q['id'] for q in raw['quotes'])}"]


@pytest.mark.parametrize("field", ["checked_by", "checked_at", "quotes", "words"])
def test_a_superseded_check_must_still_say_who_read_what_and_when(field: str) -> None:
    """A superseded check no longer counts, but the law page still names who read which quotes
    and when from it, so a record missing one of those fails the era rather than the page."""
    broken = copy.deepcopy(current_era_raw())
    earlier = next(c for c in broken["person_checks"] if c.get("superseded"))
    earlier.pop(field, None)
    if field == "words":
        earlier.pop("delegation_words", None)
    checked, problems = check_people(broken)
    assert not checked
    assert any(p.startswith("the superseded check by") and field in p for p in problems)


@pytest.mark.parametrize(("field", "value"), [("superseded", True), ("quotes", 1)])
def test_a_superseded_check_of_the_wrong_type_is_a_problem_not_a_crash(
    field: str, value: object
) -> None:
    broken = copy.deepcopy(current_era_raw())
    earlier = next(c for c in broken["person_checks"] if c.get("superseded"))
    earlier[field] = value
    checked, problems = check_people(broken)
    assert not checked
    assert any(p.startswith("the superseded check by") for p in problems)


def test_the_law_page_names_who_read_what_before_the_quotes_changed() -> None:
    from everyheir import law

    words = law.checked_words(current_era_raw())
    assert "Stephen Sookra also read the O.C.G.A. 53-2-1(b)(2)" in words
    assert (
        "Before the era's quotes changed on 2026-12-04, the O.C.G.A. 53-2-1(c)(1), O.C.G.A."
        " 53-2-1(c)(3), O.C.G.A. 53-2-1(b)(1), O.C.G.A. 53-1-1(b) quotes were cross-checked"
    ) in words
    assert (
        "Stephen Sookra read the O.C.G.A. 53-2-1(c)(1), O.C.G.A. 53-2-1(c)(3), O.C.G.A."
        " 53-2-1(b)(1) quotes, on 2026-12-02."
    ) in words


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


def era_raw(era_id: str) -> dict[str, Any]:
    return copy.deepcopy(next(e for e in raw_eras() if e["id"] == era_id))


def test_the_1863_to_1982_eras_verify_and_all_but_the_gap_are_person_checked() -> None:
    book = load_rules()
    for era_id in ("ga-1863-widow-elects", "ga-1968-gap", "ga-1969-widow-takes"):
        era = book.era(era_id)
        assert era.verified, (era_id, era.problems)
        assert era.person_checked == (era_id != "ga-1968-gap"), era_id
    widow = book.era("ga-1863-widow-elects")
    assert widow.spouse is not None
    assert widow.spouse.requires_election and widow.spouse.unsettled_line_counts == (5,)
    assert book.era("ga-1968-gap").gap_code == "rule_date_disputed"
    assert not book.era("ga-before-1863").verified


def test_every_edition_cited_for_a_parameter_must_say_it() -> None:
    raw = era_raw("ga-1863-widow-elects")
    raw["evidence"]["spouse.floor"][1]["says"] = "one-fourth part of the estate"
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any(
        "spouse.floor: quote spouse-and-descendants-1933 does not say" in p for p in problems
    )


def test_a_date_quote_cannot_support_a_rule_parameter() -> None:
    raw = era_raw("ga-1969-widow-takes")
    raw["evidence"]["spouse.floor"] = {"quote": "seymour-date", "says": "prior to July 1, 1969"}
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("spouse.floor: names quote seymour-date, a date quote" in p for p in problems)


def test_a_court_date_can_date_a_start_whose_basis_is_court() -> None:
    raw = era_raw("ga-1969-widow-takes")
    raw["start_basis"] = "court"
    raw["evidence"]["from"] = {"quote": "seymour-date", "says": "prior to July 1, 1969"}
    verified, problems = verify_era(raw, REPO_ROOT)
    assert verified, problems


def test_a_start_basis_other_than_statute_needs_a_note() -> None:
    raw = era_raw("ga-1969-widow-takes")
    raw["start_basis"] = "court"
    del raw["start_note"]
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("needs a start_note" in p for p in problems)


EDITORS_NOTE = {
    "id": "code-1863-in-force",
    "source": "ia-code-1867",
    "file": "sources/ia/code-1867/history-note.txt",
    "cite": "Revised Code of 1868, editor's note on the history of the Code",
    "text": "by an Act of the Legislature of 1861 the operation of said Code was suspended until"
    " the 1st day of January, 1863, at which time said Code went into operation.",
}


def test_an_editors_note_used_as_rule_text_still_unverifies_the_era() -> None:
    raw = era_raw("ga-1863-widow-elects")
    raw["quotes"].append(dict(EDITORS_NOTE))
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("code-1863-in-force" in p and "annotation, not statute text" in p for p in problems)


def test_every_era_that_quotes_a_source_verifies_against_the_committed_files() -> None:
    for era in load_rules().eras:
        if era.quotes:
            assert era.verified, (era.id, era.problems)


def rules_root(tmp_path: Path, edit: Any) -> Path:
    """A copy of the repo's rules and sources with one era edited in georgia.json."""
    for folder in ("rules", "sources"):
        shutil.copytree(REPO_ROOT / folder, tmp_path / folder)
    path = tmp_path / "rules" / "georgia.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    edit(next(e for e in data["eras"] if e["id"] == "ga-ocga-53-2-1"))
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return tmp_path


def test_a_person_check_lapses_when_a_rule_value_changes_under_the_same_quotes(
    tmp_path: Path,
) -> None:
    """A floor of 4/3 keeps every quote and every evidence phrase intact, so the machine check
    still passes. The person check must not: it was given for the era as it then stood."""

    def edit(era: dict[str, Any]) -> None:
        era["spouse"]["floor"] = [4, 3]

    era = load_rules(rules_root(tmp_path, edit)).era("ga-ocga-53-2-1")
    assert era.verified, era.problems
    assert not era.person_checked
    assert any("rule values changed" in p for p in era.person_problems)


def test_a_person_check_lapses_when_a_quoted_source_file_changes(tmp_path: Path) -> None:
    """The quote text can survive an edit to the file it comes from. The check is bound to the
    file's digest too, so a re-pinned source needs a fresh check."""
    root = rules_root(tmp_path, lambda era: None)
    extract = root / "sources" / "ocga" / "r85" / "53-2-1.txt"
    extract.write_text(extract.read_text(encoding="utf-8") + " extra words\n", encoding="utf-8")
    manifest = root / "sources" / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    # Release 86 prints the same text, so only the release-85 entry is re-pinned.
    (entry,) = [
        e
        for s in data["sources"]
        if s["id"] == "ocga-r85-title53"
        for e in s["extracts"]
        if e["path"] == "sources/ocga/r85/53-2-1.txt"
    ]
    assert entry["sha256"] == manifest_files(REPO_ROOT)["sources/ocga/r85/53-2-1.txt"].sha256
    entry["sha256"] = hashlib.sha256(extract.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(data), encoding="utf-8")
    era = load_rules(root).era("ga-ocga-53-2-1")
    assert era.verified, era.problems
    assert not era.person_checked
    assert any("rule values changed" in p for p in era.person_problems)


def test_a_check_without_a_rule_digest_does_not_count() -> None:
    raw = current_era_raw()
    for check in raw["person_checks"]:
        check.pop("rule_sha256", None)
    checked, problems = check_people(raw, REPO_ROOT)
    assert not checked
    assert any("rule_sha256" in p for p in problems)


def test_a_blank_quote_with_a_blank_evidence_phrase_does_not_verify() -> None:
    """An empty string is inside every text, so blank must be refused by name."""
    raw = era_raw("ga-1969-widow-takes")
    quote = next(q for q in raw["quotes"] if q["id"] == "dower-abolished")
    quote["text"] = "  "
    for item in raw["evidence"].values():
        for entry in item if isinstance(item, list) else [item]:
            if entry["quote"] == "dower-abolished":
                entry["says"] = ""
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("dower-abolished" in p and "empty" in p for p in problems)
    assert any("says nothing" in p for p in problems)


def test_a_session_law_caption_does_not_verify_as_operative_statute_text() -> None:
    """An act's caption says what the act is about. It is not the law the act makes."""
    raw = era_raw("ga-1969-widow-takes")
    caption = "An Act to abolish the right of dower"
    quote = next(q for q in raw["quotes"] if q["id"] == "dower-abolished")
    quote["text"] = caption
    for item in raw["evidence"].values():
        for entry in item if isinstance(item, list) else [item]:
            if entry["quote"] == "dower-abolished":
                entry["says"] = caption
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("dower-abolished" in p and "not found verbatim" in p for p in problems)


def survivorship_raw() -> dict[str, Any]:
    data = json.loads((REPO_ROOT / "rules" / "georgia.json").read_text(encoding="utf-8"))
    return copy.deepcopy(next(r for r in data["survivorship"] if r["id"] == "ga-ocga-53-10-2"))


def test_the_simultaneous_death_rule_loads_verified_from_its_own_quote() -> None:
    (rule,) = load_rules().survivorship_covering(date(2010, 5, 1), date(2010, 5, 1))
    assert rule.id == "ga-ocga-53-10-2"
    assert rule.verified, rule.problems
    assert rule.start == date(1998, 1, 1)
    assert rule.rule == "each_as_if_survived"
    assert "disposed of as if that individual had survived" in rule.quote.text
    assert rule.quote.file == "sources/ocga/r85/53-10-2.txt"


def test_no_simultaneous_death_rule_covers_a_death_before_1998() -> None:
    assert load_rules().survivorship_covering(date(1975, 1, 1), date(1975, 1, 1)) == []


def test_the_simultaneous_death_rule_is_person_checked() -> None:
    (rule,) = load_rules().survivorship_covering(date(2010, 5, 1), date(2010, 5, 1))
    assert rule.person_checked, rule.person_problems
    raw = survivorship_raw()
    assert {q for c in raw["person_checks"] for q in c["quotes"]} == {
        q["id"] for q in raw["quotes"]
    }
    assert "not verified" in raw["note"] and "2024-03-28" in raw["note"]


def test_a_survivorship_rule_its_quote_does_not_state_is_unverified() -> None:
    raw = survivorship_raw()
    raw["evidence"]["rule"]["says"] = "the property shall escheat"
    verified, problems = verify_survivorship(raw, REPO_ROOT)
    assert not verified
    assert any("rule" in p and "does not say" in p for p in problems)


def test_a_survivorship_rule_must_be_one_the_engine_applies() -> None:
    raw = survivorship_raw()
    raw["rule"] = "longest_lived_takes_all"
    verified, problems = verify_survivorship(raw, REPO_ROOT)
    assert not verified
    assert any("longest_lived_takes_all" in p for p in problems)


def test_the_1863_era_starts_on_code_section_2_in_two_editions() -> None:
    """Revised Code (1867) section 2 and Code of 1873 section 2, not the reviser's note. No text
    layer holds the whole sentence cleanly, so each quote is the clean part of one copy."""
    raw = era_raw("ga-1863-widow-elects")
    quotes = {q["id"]: q for q in raw["quotes"]}
    assert "code-1863-in-force" not in quotes
    assert quotes["code-1867-s2"]["text"] == (
        "This Code shall take effect on the first day of January,"
    )
    assert quotes["code-1873-s2"]["text"] == "day of January, 1863."
    assert all(q.get("use", "rule") == "rule" for q in raw["quotes"])
    assert {e["quote"] for e in raw["evidence"]["from"]} == {"code-1867-s2", "code-1873-s2"}
    era = load_rules().era("ga-1863-widow-elects")
    assert era.verified, era.problems
    assert era.start == date(1863, 1, 1)


def test_the_1863_era_is_person_checked_on_every_quote() -> None:
    era = load_rules().era("ga-1863-widow-elects")
    assert era.person_checked, era.person_problems
    raw = era_raw("ga-1863-widow-elects")
    checked = {q for c in raw["person_checks"] for q in c["quotes"]}
    assert checked == {q["id"] for q in raw["quotes"]}


CHECK_1969 = (
    "Orchestrator cross-check 2026-12-02: the 1969-07-01 start follows from Ga. L. 1968,"
    " p. 1364, Section 1 as restated by Ga. L. 1969, p. 7 (Acts with no effective date that are"
    " approved January 1 to June 30 take effect July 1) and the dower act's approval on March"
    " 26, 1969 with no effective-date section, all read in the DLG text layer of the official"
    " session laws; Seymour v. Presley's 'prior to July 1, 1969' agrees. Amendments to Code"
    " 113-902 and 113-903 between 1969 and 1982 were not yet searched when this check was"
    " recorded. Delegated check, not read by Stephen."
)


def test_the_1969_era_is_person_checked_on_every_quote_with_its_limits() -> None:
    era = load_rules().era("ga-1969-widow-takes")
    assert era.person_checked, era.person_problems
    raw = era_raw("ga-1969-widow-takes")
    checked = {q for c in raw["person_checks"] for q in c["quotes"]}
    assert checked == {q["id"] for q in raw["quotes"]}
    (check,) = raw["person_checks"]
    assert check["words"] == CHECK_1969
    assert "development evidence, not independent" in check["method"]


AMENDMENT_SEARCH_1969 = (
    "Amendment search completed 2026-12-02: no act 1969-07-01 to 1982-10-31 changes the spouse"
    " share (AMEND-1969-1982, kept outside the repo)."
)


def test_the_1969_era_records_the_amendment_search_without_touching_its_check() -> None:
    """The search result is appended to the era's note, which the rule digest leaves out, so
    the recorded check words and the person check both stand."""
    raw = era_raw("ga-1969-widow-takes")
    assert raw["note"].endswith(" " + AMENDMENT_SEARCH_1969)
    (check,) = raw["person_checks"]
    assert check["words"] == CHECK_1969
    assert load_rules().era("ga-1969-widow-takes").person_checked


def test_the_1969_era_starts_on_the_default_effective_date_rule() -> None:
    raw = era_raw("ga-1969-widow-takes")
    assert raw["start_basis"] == "statute" and raw["from"] == "1969-07-01"
    assert [e["quote"] for e in raw["evidence"]["from"]] == [
        "default-date-1968",
        "default-date-1969",
        "dower-repealer",
        "dower-approved",
    ]
    assert "seymour-date" in {q["id"] for q in raw["quotes"]}
    assert load_rules().era("ga-1969-widow-takes").verified


DEFAULT_DATE_1969 = {
    "id": "default-date-1969",
    "source": "dlg-ga-laws-1969",
    "file": "sources/dlg/ga-laws-1969/act-1.txt",
    "cite": "Ga. L. 1969, pp. 7-8, Section 1",
    "text": (
        "Section 1. Unless a different effective date is specified in an Act, any Act approved"
        " by the Governor or becoming law without his approval on or after the first day of"
        " January and prior to the first day of July of a calendar year, shall become effective"
        " on said first day of July,"
    ),
}
DOWER_APPROVED = {
    "id": "dower-approved",
    "source": "dlg-ga-laws-1969",
    "file": "sources/dlg/ga-laws-1969/act-139-approved.txt",
    "cite": "Ga. L. 1969, p. 124",
    "text": "Approved March 26, 1969.",
    "use": "date",
}


def statute_started(raw: dict[str, Any]) -> dict[str, Any]:
    """The 1969 era dated from the default effective-date rule and the act's approval line."""
    raw["start_basis"] = "statute"
    have = {q["id"] for q in raw["quotes"]}
    raw["quotes"] += [q for q in (DEFAULT_DATE_1969, DOWER_APPROVED) if q["id"] not in have]
    raw["evidence"]["from"] = [
        {"quote": "default-date-1969", "says": "shall become effective on said first day of July"},
        {"quote": "dower-approved", "says": "Approved March 26, 1969"},
    ]
    return raw


def test_a_session_law_approval_line_dates_a_statute_start() -> None:
    verified, problems = verify_era(statute_started(era_raw("ga-1969-widow-takes")), REPO_ROOT)
    assert verified, problems


def test_a_court_date_still_cannot_date_a_statute_start() -> None:
    raw = statute_started(era_raw("ga-1969-widow-takes"))
    raw["evidence"]["from"][1] = {"quote": "seymour-date", "says": "prior to July 1, 1969"}
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("from: names quote seymour-date, a date quote" in p for p in problems)


def test_an_approval_line_cannot_support_a_rule_parameter() -> None:
    raw = statute_started(era_raw("ga-1969-widow-takes"))
    raw["evidence"]["spouse.floor"] = {"quote": "dower-approved", "says": "Approved March 26"}
    verified, problems = verify_era(raw, REPO_ROOT)
    assert not verified
    assert any("spouse.floor: names quote dower-approved, a date quote" in p for p in problems)
