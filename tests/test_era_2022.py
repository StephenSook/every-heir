"""Deaths from 2022-07-01 to the end of 2026 settle under 53-2-1 as Code release 86 prints it. No
release after 86 is public, so the era rests on a current-text check: release 86's text is release
85's byte for byte, no row of the Legislative Counsel's tables of Code sections amended at the
2023 to 2026 sessions covers 53-2-1, the official 2025 supplement prints 53-2-1 with annotations
only, and the signed HB 327 rewrites the sections around it but not 53-2-1 itself."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import date
from fractions import Fraction
from pathlib import Path

import pytest

from everyheir.engine import Graph, Refusal, Settlement
from everyheir.rules import load_rules, verify_era

# This checkout, from the test's own path, not wherever the installed package points.
REPO_ROOT = Path(__file__).resolve().parents[1]

ERA = "ga-ocga-53-2-1-2022"
BEFORE = "ga-ocga-53-2-1"
# 53-2-1 and nothing longer: not 53-2-10, 53-2-1.1 or 153-2-1.
SECTION = re.compile(r"(?<![\d.-])53-2-1(?![\d]|\.\d)")
SUMMARIES = {year: f"sources/legis/summary-{year}.txt" for year in (2023, 2024, 2025, 2026)}
# A row of a table of Code sections amended: "Code Section(s)", then sections joined by commas,
# "and" or "through", then a semicolon and what happened to them.
ROW_START = re.compile(r"^\s*Code sections? \d", re.IGNORECASE)
# A row ends at its bill reference ("SB 125"); a row that wraps continues until one appears.
BILL = re.compile(r"\b[HS][BR] \d+")
CODE_SECTION = re.compile(r"\d+-\d+[A-Z]*-\d+(?:\.\d+)?[A-Z]*")
RANGE = re.compile(rf"({CODE_SECTION.pattern})\s*through\s*({CODE_SECTION.pattern})")
# Words a row may hold besides section numbers. Anything else in a row fails the parse.
ROW_WORDS = re.compile(
    r"\bthrough\b|\band\b|,|\(formerly\b|\(redesignated to\b|\bCode sections?\b|\)|\s",
    re.IGNORECASE,
)
# A row for a whole chapter or more: "Code Title 53, Chapter 2[, Article 1]; amended".
CHAPTER_ROW = re.compile(r"^\s*Code Titles? (\d+)(?:, Chapter (\d+))?", re.MULTILINE)
LATER = date(2030, 1, 1)


def text(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def raw_era(era_id: str) -> dict[str, object]:
    data = json.loads(text("rules/georgia.json"))
    (found,) = [e for e in data["eras"] if e["id"] == era_id]
    return dict(found)


def test_the_section_pattern_finds_53_2_1_and_nothing_longer() -> None:
    assert SECTION.search("Code Section 53-2-1, relating to")
    assert SECTION.search("O.C.G.A. Sections 53-1-9, 53-2-1, and")
    for other in ("53-2-10", "53-2-12", "153-2-1", "53-2-1.1", "53-2-3"):
        assert not SECTION.search(other), other


@pytest.mark.parametrize("name", ["53-1-1.txt", "53-2-1.txt", "53-10-2.txt"])
def test_release_86_prints_release_85s_text(name: str) -> None:
    assert text(f"sources/ocga/r86/{name}") == text(f"sources/ocga/r85/{name}")


def position(section: str) -> tuple[int | str, ...]:
    """A section's place in Code order, keeping letter suffixes: 53-2-1, 53-2-1A and 53-2-1.1
    are three different sections."""
    title, chapter, rest = section.split("-", 2)
    ch = re.fullmatch(r"(\d+)([A-Z]*)", chapter)
    sec = re.fullmatch(r"(\d+)(?:\.(\d+))?([A-Z]*)", rest)
    assert ch and sec, section
    return (int(title), int(ch[1]), ch[2], int(sec[1]), int(sec[2] or 0), sec[3])


def sections_in(listed: str) -> list[tuple[str, str]]:
    """Each "X through Y" as a range, however many one part holds, and every other number as a
    single section."""
    found: list[tuple[str, str]] = []
    for part in re.split(r",|/|\band\b", listed):
        found += RANGE.findall(part)
        found += [(one, one) for one in CODE_SECTION.findall(RANGE.sub(" ", part))]
    return found


def rows_in(body: str) -> list[tuple[str, str]]:
    """Every section and range in a table, former numbers after the semicolon included. A row
    whose list holds words this doesn't read fails instead of being skipped."""
    lines = [re.sub(r"(\d) -(\d)", r"\1-\2", line) for line in body.splitlines()]
    found: list[tuple[str, str]] = []
    for n, line in enumerate(lines):
        if not ROW_START.match(line):
            continue
        row, more = line, n + 1
        while not BILL.search(row) and more < len(lines) and not ROW_START.match(lines[more]):
            row, more = f"{row} {lines[more]}", more + 1
        assert ";" in row, row
        listed, after = row.split(";", 1)
        listed = re.sub(r"^\s*Code sections?", "", listed, flags=re.IGNORECASE)
        unread = ROW_WORDS.sub("", CODE_SECTION.sub("", listed))
        assert not unread, (row, unread)
        named = sections_in(listed)
        assert named, row
        found += named + sections_in(re.sub(r"\b[HS][BR] \d+.*$", "", after))
    return found


def rows(year: int) -> list[tuple[str, str]]:
    return rows_in(text(SUMMARIES[year]))


def chapters_in(body: str) -> list[tuple[int, int | None]]:
    return [(int(t), int(c) if c else None) for t, c in CHAPTER_ROW.findall(body)]


def covers(found: list[tuple[str, str]], section: str) -> bool:
    return any(position(a) <= position(section) <= position(b) for a, b in found)


@pytest.mark.parametrize("year", sorted(SUMMARIES))
def test_no_row_of_the_table_of_amended_sections_covers_53_2_1(year: int) -> None:
    found = rows(year)
    # Only table rows match ROW, so a table cut short or missing fails here.
    assert len(found) > 100, len(found)
    assert not covers(found, "53-2-1")
    # A row for all of Title 53, or for its Chapter 2, would cover 53-2-1 without naming it.
    chapters = chapters_in(text(SUMMARIES[year]))
    assert chapters, "no chapter rows read"
    assert not [c for c in chapters if c[0] == 53 and c[1] in (None, 2)]


def test_the_table_rows_parse_ranges_in_code_order() -> None:
    assert position("53-2-1") < position("53-2-1.1") < position("53-2-2") < position("53-12-1")
    assert covers([("53-2-2", "53-2-5")], "53-2-3")
    assert not covers([("53-2-2", "53-2-5")], "53-2-1")
    assert covers([("53-1-9", "53-2-3")], "53-2-1")
    # Positive controls from the tables themselves.
    assert covers(rows(2025), "53-2-3") and covers(rows(2025), "53-2-9")
    assert covers(rows(2026), "53-2-27")
    assert covers(rows(2023), "53-5-61")
    assert (53, 12) in chapters_in(text(SUMMARIES[2025]))
    assert covers(rows(2024), "48-7-40.27")
    # The lowercase "Code section" row, and former numbers listed after the semicolon.
    assert covers(rows(2025), "35-8-8") and covers(rows(2025), "43-14-8.3")
    assert position("53-2-1A") != position("53-2-1")
    assert not covers([("53-2-1A", "53-2-1A")], "53-2-1")


def test_the_parser_reads_a_spaced_number_a_chapter_row_and_refuses_unread_text() -> None:
    assert covers(rows_in("Code Sections 53 -2-1 through 53-2-5; amended."), "53-2-1")
    assert covers(rows_in("Code section 53-2-1; amended. . . SB 1"), "53-2-1")
    wrapped = (
        "Code Sections 53-2-9 through 53-2-12; amended/formerly 53-2-1\n   through 53-2-4 . . SB 1"
    )
    assert covers(rows_in(wrapped), "53-2-1")
    # Two ranges on one row: the sections and their former numbers.
    two = (
        "Code Sections 53-2-9 through 53-2-12\n    (formerly 53-1-9 through53-2-3); amended. . SB 1"
    )
    assert covers(rows_in(two), "53-2-10") and covers(rows_in(two), "53-2-1")
    assert covers(rows(2023), "14-3-706")
    assert chapters_in("Code Title 53, Chapter 2; amended.") == [(53, 2)]
    with pytest.raises(AssertionError):
        rows_in("Code Section 53-2-1 except subsection (c); amended.")


def test_the_2025_summary_says_hb_327_took_effect_july_1_2025() -> None:
    """Read only HB 327's own entry, from its "Act 310; HB 327" heading to the next act's."""
    found = text(SUMMARIES[2025])
    start = found.index("Act 310; HB 327")
    following = re.search(r"\n\s*(?:Act \d+; [HS]B \d+|O\.C\.G\.A\. INDEX)", found[start + 1 :])
    entry = found[start : start + 1 + following.start()] if following else found[start:]
    assert "53-2-3" in entry and "Effective July 1, 2025." in entry


SUPPLEMENT = "sources/legis/ocga-supplement-2025-v40.txt"


def section(found: str, heading: str, next_heading: str) -> str:
    """One section of the supplement's body, from its heading line to the next section's."""
    start = found.index(f"\n{heading}")
    return " ".join(found[start : found.index(f"\n{next_heading}", start)].split())


def test_the_2025_supplement_prints_53_2_1_with_annotations_only() -> None:
    """A supplement prints a section's text only when it changed since the 2021 edition. Through
    the 2025 session, 53-2-1 has a heading and court annotations, and no statute text."""
    found = text(SUPPLEMENT)
    assert "Including Acts of the 2025 Regular Session" in " ".join(found.split())
    rule = section(found, "53-2-1. Rules of inheritance", "53-2-2. Construction.")
    # The heading leads straight into the annotations, with no statute text between them.
    assert rule.startswith(
        "53-2-1. Rules of inheritance when decedent dies without will; effect of abandonment of"
        " child. JUDICIAL DECISIONS "
    ), rule[:200]
    for statute in ("History.", "survived by a spouse", "one-third share", "Except as provided"):
        assert statute not in rule, statute
    # Positive controls: a section HB 327 rewrote prints its text and history in the same book.
    rewritten = section(found, "53-2-2. Construction.", "53-2-3. Inheritance by children")
    assert "History." in rewritten and "§ 34/HB 327" in rewritten
    paternal = section(
        found, "53-2-3. Inheritance by children born out of wedlock.", "53-2-4. Inheritance from"
    )
    assert "may not inherit from or through the child\u2019s father" in paternal
    assert "other clear and convincing evidence that the child is the child of the" in paternal


def test_hb_327_rewrites_53_2_3_and_leaves_53_2_1_alone() -> None:
    found = text("sources/ga-laws/2025-hb327.txt")
    assert '"53-2-3.' in found and '"53-2-5.' in found and '"53-2-9.' in found
    assert '"53-2-1.' not in found
    assert "revising Code Section 53-2-1," not in found
    assert "Code Section 53-2-1 shall remain" in " ".join(found.split())


def test_the_era_carries_the_1998_values_on_release_86_quotes() -> None:
    era, before = raw_era(ERA), raw_era(BEFORE)
    assert (era["from"], era["to"], era["start_basis"]) == ("2022-07-01", "2027-01-01", "coverage")
    assert before["to"] == era["from"]
    for key in ("spouse", "descendants"):
        assert era[key] == before[key]
    evidence = dict(era["evidence"])  # type: ignore[call-overload]
    evidence.pop("coverage")
    assert evidence == before["evidence"]
    quotes = {q["id"]: q for q in era["quotes"]}  # type: ignore[attr-defined]
    for q in before["quotes"]:  # type: ignore[attr-defined]
        assert quotes[q["id"]]["text"] == q["text"]
        assert quotes[q["id"]]["file"] == q["file"].replace("/r85/", "/r86/")
    loaded = load_rules(REPO_ROOT).era(ERA)
    assert loaded.verified, loaded.problems


# HB 327's three points the era rests on, each a phrase of the signed act.
HB_327_POINTS = {
    "hb327-chapter-2-starts-at-53-2-2": "revising Code Section 53-2-2",
    "hb327-keeps-after-born-rule": "Code Section 53-2-1 shall remain",
    "hb327-father-side": "may not inherit from or through the child's father",
    "hb327-father-proof": "other clear and convincing evidence",
}


def test_the_era_quotes_each_hb_327_point_in_its_coverage_evidence() -> None:
    era = raw_era(ERA)
    coverage = {(c["quote"], c["says"]) for c in era["evidence"]["coverage"]}  # type: ignore[index]
    assert coverage == set(HB_327_POINTS.items())
    assert verify_era(era, REPO_ROOT) == (True, [])
    # Point (a) is the act's first revision in chapter 2. The search below is the other half:
    # nothing in the act revises 53-2-1.
    found = " ".join(text("sources/ga-laws/2025-hb327.txt").split())
    assert (
        "revising Code Section 53-2-1," not in found
        and "revising Code Section 53-2-1 " not in found
    )


def test_a_coverage_phrase_its_quote_does_not_state_unverifies_the_era() -> None:
    era = raw_era(ERA)
    items = era["evidence"]["coverage"]  # type: ignore[index]
    items[0] = {**items[0], "says": "revising Code Section 53-2-1"}
    verified, problems = verify_era(era, REPO_ROOT)
    assert not verified
    assert any(p.startswith("coverage: quote hb327-chapter-2-starts-at-53-2-2") for p in problems)


def family(died: date, development: bool) -> Graph:
    g = Graph.new(development=development, book=load_rules(REPO_ROOT))
    g.add_person("x", "decedent", died=(died, died), sex="M")
    g.add_holding("x", "t", "the tract", 1, 1)
    g.add_person("s", "spouse", alive_on=LATER, sex="F")
    g.add_marriage("x", "s")
    for i in range(1, 4):
        g.add_person(f"c{i}", f"child {i}", alive_on=LATER)
        g.add_child(f"c{i}", "x")
    return g


def test_a_2026_death_settles_with_the_one_third_floor() -> None:
    result = family(date(2026, 6, 1), development=False).settle("x")
    assert isinstance(result, Settlement), result
    assert result.era_id == ERA and result.person_checked
    shares = {s.heir: Fraction(s.num, s.den) for s in result.shares}
    assert shares == {
        "s": Fraction(1, 3),
        "c1": Fraction(2, 9),
        "c2": Fraction(2, 9),
        "c3": Fraction(2, 9),
    }


def test_the_era_is_person_checked_and_2027_is_refused() -> None:
    loaded = load_rules(REPO_ROOT).era(ERA)
    assert loaded.verified and loaded.person_checked, loaded.person_problems
    result = family(date(2027, 1, 1), development=False).settle("x")
    assert isinstance(result, Refusal)
    assert [r.code for r in result.reasons] == ["no_era"]


COVERAGE_SOURCES = [
    "ga-lc-summary-2023",
    "ga-lc-summary-2024",
    "ga-lc-summary-2025",
    "ga-lc-summary-2026",
    "ocga-supplement-2025-v40",
    "ga-laws-2025-hb327",
]


def test_the_era_names_the_sources_its_dates_rest_on() -> None:
    assert raw_era(ERA)["coverage_sources"] == COVERAGE_SOURCES


def test_an_era_with_coverage_sources_needs_its_coverage_evidence() -> None:
    era = raw_era(ERA)
    era["evidence"] = {k: v for k, v in era["evidence"].items() if k != "coverage"}  # type: ignore[attr-defined]
    verified, problems = verify_era(era, REPO_ROOT)
    assert not verified and "coverage: no evidence quote" in problems


def test_coverage_sources_must_be_in_the_manifest() -> None:
    era = raw_era(ERA)
    era["coverage_sources"] = [*COVERAGE_SOURCES, "no-such-source"]
    verified, problems = verify_era(era, REPO_ROOT)
    assert not verified
    assert "coverage_sources: no-such-source is not a source in sources/manifest.json" in problems


def test_a_changed_coverage_source_changes_the_rule_digest() -> None:
    """A person check binds the reports the era's dates rest on, so re-pinning one lapses it."""
    from everyheir.quotes import manifest_files
    from everyheir.rules import rule_digest

    era = raw_era(ERA)
    files = manifest_files(REPO_ROOT)
    before = rule_digest(era, files)
    path = next(p for p, f in files.items() if f.source_id == "ga-lc-summary-2024")
    moved = {**files, path: files[path].__class__(**{**vars(files[path]), "sha256": "0" * 64})}
    assert rule_digest(era, moved) != before


def copied_root(tmp_path: Path) -> Path:
    for folder in ("rules", "sources"):
        shutil.copytree(REPO_ROOT / folder, tmp_path / folder)
    return tmp_path


@pytest.mark.parametrize("damage", ["missing", "edited"])
def test_a_missing_or_edited_coverage_source_unverifies_the_era(
    tmp_path: Path, damage: str
) -> None:
    """The era's dates rest on its coverage sources, so their files are checked like quotes."""
    root = copied_root(tmp_path)
    path = root / "sources/legis/summary-2026.txt"
    if damage == "missing":
        path.unlink()
    else:
        path.write_text(path.read_text(encoding="utf-8") + "\nCode Section 53-2-1; amended.\n")
    verified, problems = verify_era(raw_era(ERA), root)
    assert not verified
    assert any(p.startswith("coverage_sources: ga-lc-summary-2026") for p in problems), problems


@pytest.mark.parametrize("source_id", ["ga-laws-2025-hb327", "ocga-supplement-2025-v40"])
def test_a_changed_pdf_origin_hash_changes_the_rule_digest(source_id: str) -> None:
    """The check rests on the signed PDF, so its origin hash is bound, not only its text's."""
    from dataclasses import replace

    from everyheir.quotes import manifest_files
    from everyheir.rules import rule_digest

    files = manifest_files(REPO_ROOT)
    era = raw_era(ERA)
    before = rule_digest(era, files)
    path = next(p for p, f in files.items() if f.source_id == source_id)
    assert files[path].origin_sha256
    moved = {**files, path: replace(files[path], origin_sha256="0" * 64)}
    assert rule_digest(era, moved) != before
    # Eras with no PDF source keep their digest, so their person checks stand.
    other = raw_era(BEFORE)
    assert rule_digest(other, moved) == rule_digest(other, files)


def test_a_blank_pdf_origin_hash_keeps_the_digest_bound_and_unverifies_the_era(
    tmp_path: Path,
) -> None:
    """Blanking an origin hash must not rebuild the old text-only digest an earlier check
    recorded, and an era resting on a PDF with no origin pin is unverified."""
    from dataclasses import replace

    from everyheir.quotes import manifest_files
    from everyheir.rules import rule_digest

    files = manifest_files(REPO_ROOT)
    era = raw_era(ERA)
    path = next(p for p, f in files.items() if f.source_id == "ga-laws-2025-hb327")
    blank = {**files, path: replace(files[path], origin_sha256="")}
    text_only = {p: replace(f, is_pdf_text=False) for p, f in blank.items()}
    assert rule_digest(era, blank) != rule_digest(era, text_only)
    root = copied_root(tmp_path)
    manifest = root / "sources/manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    for source in data["sources"]:
        if source["id"] == "ga-laws-2025-hb327":
            del source["sha256"]
    manifest.write_text(json.dumps(data), encoding="utf-8")
    verified, problems = verify_era(era, root)
    assert not verified
    assert any("ga-laws-2025-hb327" in p and "origin" in p for p in problems), problems


def test_an_unreadable_coverage_file_is_a_problem_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = copied_root(tmp_path)
    target = root / "sources/legis/summary-2026.txt"
    real = Path.read_bytes

    def refuse(self: Path) -> bytes:
        if self == target:
            raise PermissionError(13, "Permission denied")
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", refuse)
    verified, problems = verify_era(raw_era(ERA), root)
    assert not verified
    assert any("summary-2026.txt" in p and "can't be read" in p for p in problems), problems


def set_source(root: Path, source_id: str, **fields: object) -> None:
    manifest = root / "sources/manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    for source in data["sources"]:
        if source["id"] == source_id:
            source.update(fields)
    manifest.write_text(json.dumps(data), encoding="utf-8")


def test_rewriting_the_pdf_sources_as_whole_files_cannot_restore_an_older_check(
    tmp_path: Path,
) -> None:
    """Review round 4: each PDF source rewritten as a whole file pinned at its text hash, with
    the check recorded at 8fc21c9 pasted back, rebuilt that check's digest and settled 2026."""
    root = copied_root(tmp_path)
    manifest = root / "sources/manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    for source in data["sources"]:
        if source["store"] == "pdf-text":
            source["store"] = "whole"
            source["sha256"] = source.pop("text_sha256")
            source.pop("extracted_with", None)
    manifest.write_text(json.dumps(data), encoding="utf-8")
    old = subprocess.run(
        ["git", "show", "8fc21c9:rules/georgia.json"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    (old_era,) = [e for e in json.loads(old)["eras"] if e["id"] == ERA]
    rules = root / "rules/georgia.json"
    book = json.loads(rules.read_text(encoding="utf-8"))
    for era in book["eras"]:
        if era["id"] == ERA:
            era["person_checks"] = old_era["person_checks"]
    rules.write_text(json.dumps(book), encoding="utf-8")
    assert not load_rules(root).era(ERA).person_checked


def test_an_era_quoting_a_pdf_source_must_name_it_as_a_coverage_source() -> None:
    era = raw_era(ERA)
    named = era["coverage_sources"]
    assert isinstance(named, list)
    era["coverage_sources"] = [s for s in named if s != "ga-laws-2025-hb327"]
    verified, problems = verify_era(era, REPO_ROOT)
    assert not verified
    assert any("ga-laws-2025-hb327" in p and "coverage_sources must name it" in p for p in problems)


def test_an_unreadable_quoted_pdf_is_a_problem_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = copied_root(tmp_path)
    target = root / "sources/ga-laws/2025-hb327.txt"
    real = Path.read_bytes

    def refuse(self: Path) -> bytes:
        if self == target:
            raise PermissionError(13, "Permission denied")
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", refuse)
    book = load_rules(root)
    assert not book.era(ERA).verified and book.era(BEFORE).verified
    _, problems = verify_era(raw_era(ERA), root)
    assert any("2025-hb327.txt" in p and "can't be read" in p for p in problems), problems


def test_a_null_text_pin_is_a_problem_not_a_crash(tmp_path: Path) -> None:
    root = copied_root(tmp_path)
    set_source(root, "ga-laws-2025-hb327", text_sha256=None)
    book = load_rules(root)
    assert not book.era(ERA).verified and book.era(BEFORE).verified


def test_a_placeholder_origin_is_not_a_pin(tmp_path: Path) -> None:
    root = copied_root(tmp_path)
    set_source(root, "ga-laws-2025-hb327", sha256="pending")
    verified, problems = verify_era(raw_era(ERA), root)
    assert not verified
    assert any("ga-laws-2025-hb327" in p and "origin" in p for p in problems), problems


def test_the_settlement_helper_reads_this_checkouts_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}
    real = Graph.new

    def spy(**kwargs: object) -> Graph:
        seen.update(kwargs)
        return real(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Graph, "new", staticmethod(spy))
    family(date(2026, 6, 1), development=False).close()
    assert getattr(seen.get("book"), "root", REPO_ROOT) == REPO_ROOT and "book" in seen
