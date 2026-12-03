"""Deaths from 2022-07-01 to the end of 2026 settle under 53-2-1 as Code release 86 prints it. No
release after 86 is public, so the era rests on a current-text check: release 86's text is release
85's byte for byte, no table of Code sections amended at the 2024 to 2026 sessions lists 53-2-1,
the 2023 report names no act changing it, and the signed HB 327 rewrites the sections around it
but not 53-2-1 itself."""

from __future__ import annotations

import json
import re
from datetime import date
from fractions import Fraction

import pytest

from everyheir.engine import Graph, Refusal, Settlement
from everyheir.rules import REPO_ROOT, load_rules, verify_era

ERA = "ga-ocga-53-2-1-2022"
BEFORE = "ga-ocga-53-2-1"
# 53-2-1 and nothing longer: not 53-2-10, 53-2-1.1 or 153-2-1.
SECTION = re.compile(r"(?<![\d.-])53-2-1(?![\d]|\.\d)")
SUMMARIES = {2024: "summary-2024.txt", 2025: "summary-2025.txt", 2026: "summary-2026.txt"}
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


@pytest.mark.parametrize("year", sorted(SUMMARIES))
def test_no_table_of_amended_sections_lists_53_2_1(year: int) -> None:
    found = text(f"sources/legis/{SUMMARIES[year]}")
    assert f"Code sections amended and enacted at the {year} session" in found
    # The tables list hundreds of sections, so a search that finds none would be the defect.
    assert len(re.findall(r"\b\d{1,2}-\d{1,2}[A-Z]?-\d+", found)) > 300
    assert not SECTION.search(found)


def test_the_2025_table_shows_hb_327_rewrote_the_sections_around_53_2_1() -> None:
    found = text("sources/legis/summary-2025.txt")
    for section in ("53-2-2", "53-2-3", "53-2-4", "53-2-5", "53-2-9"):
        assert section in found
    assert "Effective July 1, 2025." in found


def test_the_2023_source_is_the_senate_report_and_names_no_act_changing_53_2_1() -> None:
    manifest = json.loads(text("sources/manifest.json"))
    (source,) = [s for s in manifest["sources"] if s["id"] == "ga-sro-2023"]
    assert "Not the Legislative Counsel's table" in source["note"]
    found = text(source["path"])
    assert "2023 SESSION OF THE GEORGIA GENERAL ASSEMBLY" in found
    assert "House Bill 91" in found
    assert not SECTION.search(found)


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
    assert "JUDICIAL DECISIONS" in rule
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
    loaded = load_rules().era(ERA)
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
    g = Graph.new(development=development)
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
    loaded = load_rules().era(ERA)
    assert loaded.verified and loaded.person_checked, loaded.person_problems
    result = family(date(2027, 1, 1), development=False).settle("x")
    assert isinstance(result, Refusal)
    assert [r.code for r in result.reasons] == ["no_era"]
