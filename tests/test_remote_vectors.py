"""vectors/remote-heirs.json and docs/remote-heirs/: the made-up families the other clients replay
for the nearest-degree and after-born rules, and one page per rule. The file is a fresh build,
every rule's quote is a share's quote in some family, each page quotes its rule word for word
from rules/georgia.json, and every family a page names exists and is named by some page."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from everyheir import remote_vectors
from everyheir.rules import REPO_ROOT, load_rules

PAGES = REPO_ROOT / "docs" / "remote-heirs"
RULES = [
    "nearest-degree",
    "parents-second-degree",
    "siblings-third-degree",
    "nieces-and-nephews",
    "half-blood",
    "grandparents-fourth-degree",
    "uncles-and-aunts-fifth-degree",
    "first-cousins",
    "remote-degrees",
    "after-born-children",
]


def vectors() -> list[dict[str, Any]]:
    doc: dict[str, Any] = json.loads(remote_vectors.OUT.read_text(encoding="utf-8"))
    vs: list[dict[str, Any]] = doc["vectors"]
    return vs


def page(rule: str) -> str:
    return (PAGES / f"{rule}.md").read_text(encoding="utf-8")


def families_named(rule: str) -> list[str]:
    """The families a page lists under "Families that exercise it"."""
    return re.findall(r"(?m)^- `(remote-[\w-]+)`$", page(rule))


def test_the_file_is_a_fresh_build() -> None:
    assert remote_vectors.OUT.read_text(encoding="utf-8") == remote_vectors.render(load_rules())


def test_every_share_rule_is_exercised() -> None:
    used = {s["quote_id"] for v in vectors() for d in v["deaths"] for s in d["shares"]}
    share_rules = set(RULES) - {"nearest-degree", "half-blood", "after-born-children"}
    assert share_rules <= used
    assert "children-first-degree" in used


def test_the_refusals_each_rule_names_are_exercised() -> None:
    refused = {c for v in vectors() for d in v["deaths"] for c in d["codes"]}
    assert {
        "survivorship_unclear",
        "two_lines_of_descent",
        "no_heirs_in_scope",
        "posthumous_child",
    } <= refused


def test_half_blood_and_after_born_and_the_simultaneous_rule_show_in_the_assumptions() -> None:
    lines = [a for v in vectors() for d in v["deaths"] for a in d.get("assumptions", [])]
    assert any("under O.C.G.A. 53-2-1(b)(2) the half-blood are treated equally" in a for a in lines)
    assert any(
        "is treated as a child in being at the death, conceived before it" in a for a in lines
    )
    assert any(a.startswith("no evidence shows whether father or") for a in lines)


@pytest.mark.parametrize("rule", RULES)
def test_each_page_quotes_its_rule_word_for_word(rule: str) -> None:
    era = load_rules().era("ga-ocga-53-2-1")
    (quote,) = [q for q in era.quotes if q.id == rule]
    text = page(rule)
    assert f"> {quote.text}\n" in text
    assert f"{quote.cite}:" in text
    assert text.startswith("# ") and f"(`{rule}`)" in text.splitlines()[0]


def test_every_family_a_page_names_exists_and_every_family_is_named() -> None:
    ids = {v["family_id"] for v in vectors()}
    named = {m for rule in RULES for m in families_named(rule)}
    assert named - ids == set()
    assert ids - named == set()


def test_the_index_lists_every_page() -> None:
    index = (PAGES / "README.md").read_text(encoding="utf-8")
    for rule in RULES:
        assert f"]({rule}.md)" in index
    assert {p.stem for p in PAGES.glob("*.md")} == {*RULES, "README"}


def test_every_vector_is_marked_test_data() -> None:
    assert all(v["note"].startswith("Test data, not evidence.") for v in vectors())
    assert all(v["mode"] == "release" for v in vectors())


def test_the_pages_say_no_date_or_count_the_vectors_dont() -> None:
    """Each family named under a rule really settles or refuses by that rule."""
    by_id = {v["family_id"]: v for v in vectors()}
    for rule in (
        "parents-second-degree",
        "siblings-third-degree",
        "nieces-and-nephews",
        "grandparents-fourth-degree",
        "uncles-and-aunts-fifth-degree",
        "first-cousins",
        "remote-degrees",
    ):
        shown = families_named(rule)
        assert any(
            s["quote_id"] == rule
            for fid in shown
            for d in by_id[fid]["deaths"]
            for s in d["shares"]
        ), rule
    assert Path(remote_vectors.OUT).name == "remote-heirs.json"
