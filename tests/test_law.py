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
