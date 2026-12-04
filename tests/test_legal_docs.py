"""docs/LEGAL_DESIGN.md and docs/UPL-NOTE.md name code and tests as evidence. Every path they cite
exists, every test they name is in the file they name it in, every refusal code they cite is in
the catalog, their counts match the catalog and the sealed result, and every Justia link is
labelled unofficial. The README links both."""

from __future__ import annotations

import json
import re
from collections import Counter

import pytest

from everyheir.rules import REPO_ROOT

DOCS = ["docs/LEGAL_DESIGN.md", "docs/UPL-NOTE.md"]
# A test file, then the tests it holds: "`file` (`a`, `b`)" or "`file`: `a`, `b`" to the line's end.
FILE_THEN_TESTS = re.compile(r"`([\w./-]+\.(?:py|ts|swift|kt))`(?: \(([^)]*)\)|: ([^\n]*))")


def text(name: str) -> str:
    return (REPO_ROOT / name).read_text(encoding="utf-8")


def named_tests(doc: str) -> list[tuple[str, str]]:
    return [
        (path, test)
        for path, inner, rest in FILE_THEN_TESTS.findall(doc)
        for test in re.findall(r"`(\w+)`", inner or rest)
    ]


def catalog() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = json.loads(text("docs/refusals.json"))["refusals"]
    return rows


@pytest.mark.parametrize("name", DOCS)
def test_every_cited_path_exists(name: str) -> None:
    ticks = re.findall(r"`([^`\s]+)`", text(name))
    paths = [t for t in ticks if "/" in t and not t.startswith("http")]
    assert len(paths) >= 10
    assert [p for p in paths if not (REPO_ROOT / p).exists()] == []


@pytest.mark.parametrize("name", DOCS)
def test_every_named_test_is_in_its_file(name: str) -> None:
    missing = [
        f"{path}::{test}"
        for path, test in named_tests(text(name))
        if test not in (REPO_ROOT / path).read_text(encoding="utf-8")
    ]
    assert missing == []


def test_the_design_names_tests_to_check() -> None:
    assert len(named_tests(text("docs/LEGAL_DESIGN.md"))) >= 20


@pytest.mark.parametrize("name", DOCS)
def test_every_cited_refusal_code_is_in_the_catalog(name: str) -> None:
    tests = {test for _, test in named_tests(text(name))}
    snake = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", text(name))) - tests
    assert snake
    assert sorted(snake - {str(row["code"]) for row in catalog()}) == []


def test_the_refusal_counts_match_the_catalog() -> None:
    rows = catalog()
    when = Counter(str(row["when"][0]) for row in rows)  # type: ignore[index]
    split = (
        f"There are {len(rows)} codes in `docs/refusals.json`: {when['settle']} when a death"
        f" settles, {when['entry']} while a family is entered, {when['model_tool']} from the model"
        f" tools, {when['holdings']} in holdings, {when['court_check']} in the court check and"
        f" {when['phone_store']} when a phone checks its data."
    )
    assert split in text("docs/LEGAL_DESIGN.md")
    assert f"names why ({len(rows)} codes)" in text("docs/UPL-NOTE.md")


def test_the_sealed_result_matches_the_facts() -> None:
    facts = json.loads(text("facts/FACTS.json"))["facts"]
    value = {k: facts[f"court.sealed.{k}"]["value"] for k in ("matched", "figures")}
    value |= {k: facts[f"court.sealed.{k}"]["value"] for k in ("mismatched", "refused")}
    sentence = (
        f"{value['matched']} of {value['figures']} court figures matched,"
        f" {value['mismatched']} mismatched and {value['refused']} were refused"
    )
    assert sentence in text("docs/LEGAL_DESIGN.md")


@pytest.mark.parametrize("name", DOCS)
def test_every_justia_link_is_labelled_unofficial(name: str) -> None:
    lines = [line for line in text(name).splitlines() if "justia.com" in line]
    assert [line for line in lines if "unofficial" not in line.lower()] == []


def test_the_note_names_the_justia_copy_as_unofficial() -> None:
    assert "Justia, an unofficial copy" in text("docs/UPL-NOTE.md")


def test_the_readme_links_both() -> None:
    readme = text("README.md")
    for name in DOCS:
        assert f"]({name})" in readme, name
