"""docs/law.md is written from rules/georgia.json by scripts/write_law.py: every rule era with what
the engine does under it, its status, and every quote word for word. --check fails when the
committed file is stale."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

from everyheir import law
from everyheir.rules import REPO_ROOT, load_rules

DOC = REPO_ROOT / "docs" / "law.md"
SCRIPT = REPO_ROOT / "scripts" / "write_law.py"


def text() -> str:
    return DOC.read_text(encoding="utf-8")


def test_the_committed_page_is_what_the_rules_give() -> None:
    assert text() == law.render(load_rules())
    run = subprocess.run(
        [sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True, timeout=120
    )
    assert run.returncode == 0, run.stderr


def test_check_fails_on_a_stale_page(tmp_path: Path) -> None:
    stale = tmp_path / "law.md"
    stale.write_text(text().replace("Georgia", "Georgie", 1), encoding="utf-8")
    run = subprocess.run(
        [sys.executable, str(SCRIPT), "--check", "--path", str(stale)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 1 and "stale" in run.stderr


def flat(value: str) -> str:
    return " ".join(value.split())


def test_every_quote_is_there_word_for_word_with_its_cite_and_source() -> None:
    book = load_rules()
    quotes = [q for era in book.eras for q in era.quotes] + [r.quote for r in book.survivorship]
    assert len(quotes) >= 20
    page = text()
    quoted = flat(" ".join(line[2:] for line in page.splitlines() if line.startswith("> ")))
    for q in quotes:
        assert flat(q.reading_text) in quoted, q.id
        assert f"[{q.cite}]({q.url})" in page, q.id
        assert q.sha256 in page, q.id


def test_every_era_has_a_row_and_a_section_with_its_dates_and_status() -> None:
    book = load_rules()
    page = text()
    rows = [line for line in page.splitlines() if line.startswith("| `ga-")]
    assert [r.split("`")[1] for r in rows] == [e.id for e in book.eras]
    for era in book.eras:
        assert f"## {era.title}" in page, era.id
        assert str(era.start) in page and (era.end is None or str(era.end) in page)
        if era.gap_code:
            assert era.gap_reason in page and f"`{era.gap_code}`" in page
        elif not era.verified:
            assert all(p in page for p in era.problems), era.id


def test_each_rows_words_follow_that_eras_spouse_rule() -> None:
    rows = {r.split("`")[1]: r for r in text().splitlines() if r.startswith("| `ga-")}
    for era in load_rules().eras:
        row, rule = rows[era.id], era.spouse
        if era.gap_code or not era.verified or rule is None:
            assert "Refuses every death" in row, era.id
            continue
        assert f"never less than {Fraction(rule.floor_num, rule.floor_den)}." in row, era.id
        assert ("`election_unknown`" in row) == rule.requires_election, era.id
        assert ("`spouse_not_covered`" in row) == (rule.applies_to == "widow"), era.id
        assert ("`shares_count_unsettled`" in row) == bool(rule.unsettled_line_counts), era.id
        for count in rule.unsettled_line_counts:
            assert f"exactly {count} child lines" in row, era.id


def test_every_era_note_is_there_without_research_references() -> None:
    page = flat(text())
    assert "outside the repo" not in page and "AMEND-" not in page
    for era in load_rules().eras:
        assert flat(law.public_note(era.note)) in page, era.id
    note = next(e.note for e in load_rules().eras if "AMEND-" in e.note)
    assert law.public_note(note) == note.replace(" (AMEND-1969-1982, kept outside the repo)", "")
    assert law.public_note(note) != note


def test_every_refusal_code_the_page_names_exists() -> None:
    doc = json.loads((REPO_ROOT / "docs" / "refusals.json").read_text(encoding="utf-8"))
    codes = {r["code"] for r in doc["refusals"]}
    named = set(re.findall(r"`([a-z_]+)`", text())) - {e.id for e in load_rules().eras}
    named -= {"rules"}
    assert named and named <= codes, named - codes


def test_the_page_links_the_refusals_page_and_its_data() -> None:
    page = text()
    assert "[refusals.md](refusals.md)" in page and "[refusals.json](refusals.json)" in page
    assert (DOC.parent / "refusals.md").is_file() and (DOC.parent / "refusals.json").is_file()


def test_the_page_says_georgia_only_and_not_legal_advice() -> None:
    first = text().split("\n## ", 1)[0]
    assert "Georgia only." in first and "not legal advice" in first
    assert load_rules().sha256 in first


@pytest.mark.parametrize("mark", [chr(0x2014), chr(0x2013), ";"])
def test_our_own_words_have_no_dashes_or_semicolons(mark: str) -> None:
    """Statute text is quoted as printed and each era's note comes from the rules file as it
    is, so only the lines this page's writer composes are checked."""
    notes = {law.public_note(e.note) for e in load_rules().eras}
    own = [line for line in text().splitlines() if not line.startswith("> ") and line not in notes]
    assert len(own) > 40
    assert not [line for line in own if mark in line]


DELEGATED = "every quote was cross-checked by a Claude session Stephen delegated the check to"


def section(era_id: str) -> str:
    """The status line of one era's section: the line that starts with its id."""
    (line,) = [x for x in text().splitlines() if x.startswith(f"`{era_id}`, ")]
    return line


def test_no_status_says_a_person_checked_what_a_delegated_session_checked() -> None:
    assert "checked by a person" not in text()
    for name in ("facts/FACTS.json", "docs/FACTS.md"):
        assert "checked by a person" not in (REPO_ROOT / name).read_text(encoding="utf-8"), name


@pytest.mark.parametrize(
    ("era_id", "when"),
    [
        ("ga-1863-widow-elects", "2026-12-02"),
        ("ga-1969-widow-takes", "2026-12-02"),
        ("ga-ocga-53-2-1", "2026-12-04"),
        ("ga-ocga-53-10-2", "2026-12-02"),
    ],
)
def test_each_checked_rule_says_who_checked_it(era_id: str, when: str) -> None:
    line = section(era_id)
    assert f"Verified, and {DELEGATED}, on {when}." in line


def test_stephens_own_reads_are_named_with_the_quotes_each_covered() -> None:
    """His read of the nine nearest-degree quotes counts now; his earlier read of four quotes,
    made before those nine were added, is named as earlier."""
    line = section("ga-ocga-53-2-1")
    assert (
        "Stephen Sookra also read the O.C.G.A. 53-2-1(b)(2), O.C.G.A. 53-2-1(c)(2), O.C.G.A."
        " 53-2-1(c)(4), O.C.G.A. 53-2-1(c)(5), O.C.G.A. 53-2-1(c)(6), O.C.G.A. 53-2-1(c)(7),"
        " O.C.G.A. 53-2-1(c)(8) quotes, on 2026-12-04."
    ) in line
    assert (
        "Before the era's quotes changed on 2026-12-04, the O.C.G.A. 53-2-1(c)(1), O.C.G.A."
        " 53-2-1(c)(3), O.C.G.A. 53-2-1(b)(1), O.C.G.A. 53-1-1(b) quotes were cross-checked by a"
        " Claude session Stephen delegated the check to, on 2026-12-02, and Stephen Sookra read"
        " the O.C.G.A. 53-2-1(c)(1), O.C.G.A. 53-2-1(c)(3), O.C.G.A. 53-2-1(b)(1) quotes, on"
        " 2026-12-02."
    ) in line
    assert "Stephen Sookra" not in section("ga-1863-widow-elects")


def test_a_check_whose_quotes_changed_is_not_named() -> None:
    raw = json.loads((REPO_ROOT / "rules" / "georgia.json").read_text(encoding="utf-8"))
    era = next(e for e in raw["eras"] if e["id"] == "ga-ocga-53-2-1")
    assert len(law.counted_checks(era, REPO_ROOT)) == 2
    (his,) = [
        c
        for c in era["person_checks"]
        if c["checked_by"] == "Stephen Sookra" and not c.get("superseded")
    ]
    his["quotes_sha256"] = "0" * 64
    assert [c["checked_by"] for c in law.counted_checks(era, REPO_ROOT)] == [
        "Claude orchestrator (delegated by Stephen)"
    ]


def test_the_summary_names_the_code_the_engine_gives_when_every_child_died_first() -> None:
    """With no spouse and every child dead first, the engine refuses all_children_predeceased
    when a grandchild survives. With no descendant left, an era that quotes the nearest-degree
    rule settles on a living parent, and an older era refuses no_heirs_in_scope. The page says
    each."""
    from datetime import date

    from everyheir.engine import Graph, Refusal

    def codes(grandchild: bool, year: int = 2010, mother: bool = False) -> set[str]:
        g = Graph.new()
        try:
            g.add_person("x", "decedent", died=(date(year, 6, 1), date(year, 6, 1)), sex="M")
            if mother:
                g.add_person("m", "mother", alive_on=date(year + 1, 1, 1))
                g.add_child("x", "m")
            g.add_person("c", "child", died=(date(year - 5, 1, 1), date(year - 5, 1, 1)))
            g.add_child("c", "x")
            if grandchild:
                g.add_person("g", "grandchild", alive_on=date(year + 1, 1, 1))
                g.add_child("g", "c")
            g.add_holding("x", "t", "t", 1, 1)
            result = g.settle("x")
        finally:
            g.close()
        return {r.code for r in result.reasons} if isinstance(result, Refusal) else set()

    assert codes(grandchild=True) == {"all_children_predeceased"}
    assert codes(grandchild=False) == {"no_heirs_in_scope"}
    assert codes(grandchild=False, mother=True) == set()
    assert codes(grandchild=False, year=1990, mother=True) == {"no_heirs_in_scope"}
    page = " ".join((REPO_ROOT / law.OUTPUT).read_text(encoding="utf-8").split())
    assert (
        "if a child's descendants survive, the death is refused (`all_children_predeceased`)"
        in page
    )
    assert (
        "If no descendant survives, an era that quotes the nearest-degree rule"
        " (`ga-ocga-53-2-1`, `ga-ocga-53-2-1-2022`) settles it on the nearest relatives by degree"
        in page
    )
    assert "an earlier era that settles deaths refuses it (`no_heirs_in_scope`)" in page
